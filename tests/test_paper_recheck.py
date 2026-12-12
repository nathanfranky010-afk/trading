"""An unvalidated paper attempt is retried once the signal is validated and still fresh."""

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
from app.database.models import (
    Block,
    LiquidityEstimate,
    MarketRegime,
    SubnetCorrelation,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)
from app.database.models.btps import PaperAlert, PaperAttempt, PaperEntry, PaperOrder
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.paper.account import open_account
from app.paper.boundary import authorize
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.recheck import recheck_unvalidated, within_recheck_window
from app.paper.worker import arm, returns_provider
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, validate_signal

pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


WHEN = datetime(2026, 12, 8, 6, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO
ALPHA = 1_000
LAG = 150


def test_the_recheck_window_is_the_lag_behind_the_watermark() -> None:
    assert within_recheck_window(850, 1000, LAG) is True
    assert within_recheck_window(1000, 1000, LAG) is True
    assert within_recheck_window(849, 1000, LAG) is False
    assert within_recheck_window(1001, 1000, LAG) is False


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_validated_signal_is_filled_once_and_stale_or_other_reasons_stay() -> None:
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
            signal_block = _signal_block(session)
            watermark = signal_block + 40
            ensure_block_span(connection, signal_block - 2, watermark + 1)
            for number in range(signal_block - 2, signal_block + 1):
                _block(session, number)
            session.flush()
            first, second = _lifecycles(session, signal_block)
            _market(session, first, second, signal_block)
            version, run = _strategy(session, signal_block)
            fresh = _signal(session, version, run, first, "recheck-fresh", signal_block)
            stale = _signal(session, version, run, first, "recheck-stale", watermark - (LAG + 1))
            other = _signal(session, version, run, first, "recheck-other", signal_block - 1)
            account = open_account(session, "recheck-paper", 100 * TAO, WHEN)
            authorize(session, "REALTIME_PAPER", account.account_id, "recheck-run")
            worker = arm(session, account.account_id, SIZE, Decimal("0.01"), Decimal("0.05"), WHEN)
            worker.last_block = watermark
            worker.last_signal_id = "recheck-head"
            checkpoint = session.get(StrategyCheckpoint, CONSUMER)
            if checkpoint is None:
                session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=watermark, updated_at=WHEN))
            else:
                checkpoint.watermark_block = watermark
                checkpoint.updated_at = WHEN
            session.add(PaperAttempt(account_id=account.account_id, signal_id=fresh.signal_id, block_number=signal_block, reason="unvalidated"))
            session.add(PaperAttempt(account_id=account.account_id, signal_id=stale.signal_id, block_number=stale.as_of_block, reason="unvalidated"))
            session.add(PaperAttempt(account_id=account.account_id, signal_id=other.signal_id, block_number=other.as_of_block, reason="missing_correlation"))
            session.flush()
            policy = stored_policy(worker, PaperRiskLimits())
            assert recheck_unvalidated(
                session,
                account.account_id,
                policy,
                SIZE,
                watermark=watermark,
                max_lag_blocks=LAG,
                returns_for=returns_provider,
            ) == 0
            approve_strategy(session, version.id, "research-operator", "recheck fixture", WHEN)
            validate_signal(session, fresh.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN)
            validate_signal(session, stale.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN)
            filled = recheck_unvalidated(
                session,
                account.account_id,
                policy,
                SIZE,
                watermark=watermark,
                max_lag_blocks=LAG,
                returns_for=returns_provider,
            )
            assert filled == 1
            again = recheck_unvalidated(
                session,
                account.account_id,
                policy,
                SIZE,
                watermark=watermark,
                max_lag_blocks=LAG,
                returns_for=returns_provider,
            )
            assert again == 0
            buys = session.scalar(
                select(func.count()).select_from(PaperEntry).where(
                    PaperEntry.account_id == account.account_id,
                    PaperEntry.kind == "buy",
                )
            )
            assert buys == 1
            fresh_attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == fresh.signal_id))
            stale_attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == stale.signal_id))
            other_attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == other.signal_id))
            assert fresh_attempt.reason != "unvalidated"
            assert stale_attempt.reason == "unvalidated"
            assert other_attempt.reason == "missing_correlation"
            assert worker.last_block == watermark
            assert worker.last_signal_id == "recheck-head"
            orders = session.scalars(select(PaperOrder).where(PaperOrder.account_id == account.account_id)).all()
            assert orders
            assert all(row.execution_enabled is False for row in orders)
            alert = session.scalar(select(PaperAlert).where(PaperAlert.account_id == account.account_id, PaperAlert.code == "recheck"))
            assert alert is not None and "prior_reason=unvalidated" in alert.message
            assert account.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()


def _signal_block(session: Session) -> int:
    head = session.scalar(select(func.max(Block.block_number))) or 9_600_000
    return int(head) + 5


def _block(session: Session, number: int) -> None:
    if session.get(Block, number) is None:
        session.add(
            Block(
                block_number=number,
                block_hash=f"recheck-{number}",
                block_time=WHEN,
                spec_version=493,
                source="backfill",
            )
        )


def _lifecycles(session: Session, block: int) -> tuple[SubnetLifecycle, SubnetLifecycle]:
    netuid = int(session.scalar(select(func.max(SubnetLifecycle.netuid))) or 0) + 1
    first = SubnetLifecycle(
        netuid=netuid,
        registered_at_block=block,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=block,
    )
    second = SubnetLifecycle(
        netuid=netuid + 1,
        registered_at_block=block,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=block,
    )
    session.add(first)
    session.add(second)
    session.flush()
    return first, second


def _market(session: Session, first: SubnetLifecycle, second: SubnetLifecycle, block: int) -> None:
    for offset, price in ((-2, 100), (-1, 110), (0, 121)):
        session.add(
            SubnetPoolSnapshot(
                block_number=block + offset,
                lifecycle_id=first.id,
                tao_reserve_rao=1_000 * TAO,
                alpha_reserve_rao=1_000_000,
                spot_price_rao=price,
            )
        )
    session.add(
        LiquidityEstimate(
            lifecycle_id=first.id,
            block_number=block,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version=MODEL_VERSION,
            quoted_at=WHEN,
            fee_rao=0,
            output_rao=ALPHA,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(
        MarketRegime(
            scope="subnet",
            lifecycle_id=first.id,
            as_of_block=block,
            model_version="btas-regime-v2",
            label="sideways",
        )
    )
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
    strategy = Strategy(id="recheck_probe", name="recheck", status="RESEARCH", validation_status="UNVALIDATED")
    session.add(strategy)
    session.flush()
    version = StrategyVersion(
        strategy_id=strategy.id,
        version="0",
        code_hash="recheck",
        config_hash="recheck",
        created_at=WHEN,
    )
    session.add(version)
    session.flush()
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=block, status="completed")
    session.add(run)
    session.flush()
    return version, run


def _signal(session, version, run, lifecycle, signal_id: str, block: int) -> StrategySignal:
    signal = StrategySignal(
        signal_id=signal_id,
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=lifecycle.id,
        netuid=lifecycle.netuid,
        action="BUY",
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
