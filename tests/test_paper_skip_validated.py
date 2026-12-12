"""Skip-ahead keeps an untried validated buy, and leaves an attempt for one that is not validated yet."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.liquidity import MODEL_VERSION
from app.config.loader import environment_value, project_root
from app.database.models import Block, LiquidityEstimate, MarketRegime, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperAttempt, PaperEntry
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.paper.account import open_account
from app.paper.boundary import authorize
from app.paper.follow import consider_follow_skip
from app.paper.worker import arm, run_once
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, validate_signal

pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


WHEN = datetime(2026, 12, 8, 8, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO
ALPHA = 1_000
LAG = 150


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_passed_validated_buy_is_processed_and_an_unvalidated_one_is_retried(monkeypatch) -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            base = _base(session)
            watermark = base + 500
            ready = base + 480
            waiting = base + 400
            stale = base + 200
            ensure_block_span(connection, stale - 2, watermark + 1)
            for number in list(range(waiting - 2, waiting + 1)) + list(range(ready - 2, ready + 1)):
                _block(session, number)
            session.flush()
            first, second = _lifecycles(session, waiting - 2)  # Both markets exist throughout the quoted history.
            _book(session, first, ready)
            _book(session, second, waiting)
            session.add(
                SubnetPoolSnapshot(
                    block_number=waiting,
                    lifecycle_id=first.id,
                    tao_reserve_rao=1_000 * TAO,
                    alpha_reserve_rao=1_000_000,
                    spot_price_rao=121,
                )
            )
            _pair(session, first, second, waiting)
            version, run = _strategy(session, watermark)
            fresh = _signal(session, version, run, first, "skip-ready", ready, "BUY")
            later = _signal(session, version, run, second, "skip-waiting", waiting, "BUY")
            old = _signal(session, version, run, first, "skip-old", stale, "BUY")
            hold = _signal(session, version, run, first, "skip-hold", waiting, "HOLD")
            approve_strategy(session, version.id, "research-operator", "skip fixture", WHEN)
            validate_signal(session, fresh.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN)
            checkpoint = session.get(StrategyCheckpoint, CONSUMER)
            if checkpoint is None:
                session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=watermark, updated_at=WHEN))
            else:
                checkpoint.watermark_block = watermark
                checkpoint.updated_at = WHEN
            account = open_account(session, "skip-validated-paper", 100 * TAO, WHEN)
            authorize(session, "REALTIME_PAPER", account.account_id, "skip-validated-run")
            worker = arm(session, account.account_id, SIZE, Decimal("0.01"), Decimal("0.05"), WHEN)
            worker.last_block = watermark
            worker.last_signal_id = "z"
            session.flush()
            moved = consider_follow_skip(session, worker, max_lag_blocks=LAG, skip_ahead=True, now=WHEN)
            assert moved is not None
            assert worker.last_block == ready - 1
            assert worker.last_signal_id == ""
            assert _reason(session, later.signal_id) == "unvalidated"
            assert _reason(session, old.signal_id) is None
            assert _reason(session, hold.signal_id) is None
            assert _reason(session, fresh.signal_id) is None
            run_once(session, account.account_id, limit=20)
            assert _reason(session, fresh.signal_id) == "approved"
            # Approval arrives after the other position was posted. Recheck must not use
            # the passed signal's older price or mark that new position at an earlier block.
            validate_signal(session, later.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN + timedelta(seconds=1))
            observed = WHEN + timedelta(seconds=5)
            session.add(Block(block_number=ready + 1, block_hash=f"skip-{ready + 1}", parent_hash=f"skip-{ready}",
                              block_time=observed, spec_version=493, source="live"))
            session.flush()
            _book(session, second, ready + 1, quoted_at=observed)
            monkeypatch.setattr("app.paper.pricing.utc_now", lambda: observed)
            run_once(session, account.account_id, limit=20)
            assert _reason(session, later.signal_id) == "approved"
            assert _buys(session, account.account_id) == 2
            run_once(session, account.account_id, limit=20)
            assert _buys(session, account.account_id) == 2
            assert _reason(session, old.signal_id) is None
            assert account.execution_enabled is False
            assert worker.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()


def _reason(session: Session, signal_id: str) -> str | None:
    row = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == signal_id))
    return None if row is None else row.reason


def _buys(session: Session, account_id: int) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account_id, PaperEntry.kind == "buy")
        )
        or 0
    )


def _base(session: Session) -> int:
    blocks = session.scalar(select(func.max(Block.block_number))) or 0
    signals = session.scalar(select(func.max(StrategySignal.as_of_block))) or 0
    quotes = session.scalar(select(func.max(LiquidityEstimate.block_number))) or 0
    return max(int(blocks), int(signals), int(quotes)) + 1000


def _block(session: Session, number: int) -> None:
    if session.get(Block, number) is None:
        session.add(Block(block_number=number, block_hash=f"skip-{number}", block_time=WHEN, spec_version=493, source="backfill"))


def _lifecycles(session: Session, block: int) -> tuple[SubnetLifecycle, SubnetLifecycle]:
    netuid = int(session.scalar(select(func.max(SubnetLifecycle.netuid))) or 0) + 1
    first = SubnetLifecycle(netuid=netuid, registered_at_block=block, mechanism=1, market_kind="alpha_amm", first_seen_block=block)
    second = SubnetLifecycle(netuid=netuid + 1, registered_at_block=block, mechanism=1, market_kind="alpha_amm", first_seen_block=block)
    session.add(first)
    session.add(second)
    session.flush()
    return first, second


def _book(session: Session, lifecycle: SubnetLifecycle, block: int, *, quoted_at=WHEN) -> None:
    for offset, price in ((-2, 100), (-1, 110), (0, 121)):
        session.add(
            SubnetPoolSnapshot(
                block_number=block + offset,
                lifecycle_id=lifecycle.id,
                tao_reserve_rao=1_000 * TAO,
                alpha_reserve_rao=1_000_000,
                spot_price_rao=price,
            )
        )
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle.id,
            block_number=block,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version=MODEL_VERSION,
            quoted_at=quoted_at,
            fee_rao=0,
            output_rao=ALPHA,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(
        MarketRegime(scope="subnet", lifecycle_id=lifecycle.id, as_of_block=block, model_version="btas-regime-v2", label="sideways")
    )


def _pair(session: Session, first: SubnetLifecycle, second: SubnetLifecycle, block: int) -> None:
    left, right = sorted((first.id, second.id))
    session.add(
        SubnetCorrelation(
            lifecycle_a=left,
            lifecycle_b=right,
            basis="alpha_tao",
            window="24h",
            as_of_block=block,
            method="pearson",
            observations=30,
            coefficient=Decimal("0"),
            model_version="paper-v1",
        )
    )
    session.flush()


def _strategy(session: Session, block: int) -> tuple[StrategyVersion, StrategyRun]:
    strategy = Strategy(id="skip_validated_probe", name="skip", status="RESEARCH", validation_status="UNVALIDATED")
    session.add(strategy)
    session.flush()
    version = StrategyVersion(strategy_id=strategy.id, version="0", code_hash="skip", config_hash="skip", created_at=WHEN)
    session.add(version)
    session.flush()
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=block, status="completed")
    session.add(run)
    session.flush()
    return version, run


def _signal(session, version, run, lifecycle, signal_id: str, block: int, action: str) -> StrategySignal:
    signal = StrategySignal(
        signal_id=signal_id,
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=lifecycle.id,
        netuid=lifecycle.netuid,
        action=action,
        signal_score=None,
        score_is_probability=False,
        as_of_block=block,
        as_of=WHEN,
        expires_at=None,
        reference_price_rao=5_000_000,
        entry_quote_rao=None,
        data_quality="fixture",
        validation_status="UNVALIDATED",
        execution_enabled=False,
        input_version=signal_id,
    )
    session.add(signal)
    session.flush()
    return signal
