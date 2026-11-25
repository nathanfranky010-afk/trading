"""A historical replay fills from the signal block and does not post that fill twice."""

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

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import (
    Block,
    CollectionCheckpoint,
    LiquidityEstimate,
    MarketRegime,
    SubnetCorrelation,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)
from app.database.models.btps import PaperEntry, PaperReplayRun, PaperWorker
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.replay import open_replay, resume_replay, step, stop_replay
from app.risk.decision import Policy
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, validate_signal

WHEN = datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)
BLOCK = 9_630_000
TAO = 1_000_000_000
SIZE = 10 * TAO
ALPHA = 1_000
POLICY = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
RETURNS = (Decimal("0.01"), Decimal("-0.01"))


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_replay_matches_a_second_run_and_ignores_a_later_quote() -> None:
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
            replay_marks = session.scalar(
                select(func.count()).select_from(CollectionCheckpoint).where(CollectionCheckpoint.stream == "paper_replay")
            )
            live_marks = session.scalar(
                select(func.count()).select_from(CollectionCheckpoint).where(CollectionCheckpoint.stream == "live_blocks")
            )
            _blocks(session)
            lifecycle = _market(session)
            with pytest.raises(ConfigError, match="gap"):
                account = open_account(session, "replay-gap", 100 * TAO, WHEN)
                authorize(session, "HISTORICAL_REPLAY", account.account_id, "replay-gap")
                open_replay(session, account.account_id, "replay-gap", BLOCK, BLOCK + 2, SIZE, POLICY, WHEN, RETURNS)
            signal = _signal(session, lifecycle, "replay-clock-buy")
            first = _once(session, signal, "replay-clock-a")
            second = _once(session, signal, "replay-clock-b")
            assert first.tao_rao == second.tao_rao == 90 * TAO
            assert first.alpha_rao[lifecycle.id] == second.alpha_rao[lifecycle.id] == ALPHA
            assert first.execution_enabled is False and second.execution_enabled is False
            assert session.scalar(
                select(func.count()).select_from(CollectionCheckpoint).where(CollectionCheckpoint.stream == "paper_replay")
            ) == replay_marks
            assert session.scalar(
                select(func.count()).select_from(CollectionCheckpoint).where(CollectionCheckpoint.stream == "live_blocks")
            ) == live_marks
            transaction.rollback()
    finally:
        engine.dispose()


def _once(session: Session, signal: StrategySignal, name: str):
    account = open_account(session, name, 100 * TAO, WHEN)
    authorize(session, "HISTORICAL_REPLAY", account.account_id, name)
    run = open_replay(session, account.account_id, name, BLOCK, BLOCK, SIZE, POLICY, WHEN, RETURNS)
    assert run.status == "paused" and run.execution_enabled is False
    assert run.decoder_id == "stake-event-spec491-v1"
    assert session.get(PaperWorker, account.account_id) is None
    held = step(session, name, WHEN)
    assert held.processed == 0 and held.status == "paused"
    approve_strategy(session, signal.version_id, "research-operator", "fixture coverage", WHEN)
    validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
    resume_replay(session, name, WHEN)
    walked = step(session, name, WHEN)
    assert walked.processed == 1 and walked.last_block == BLOCK and walked.execution_enabled is False
    again = step(session, name, WHEN)
    assert again.processed == 0
    assert session.scalar(
        select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "buy")
    ) == 1
    stored = session.get(PaperReplayRun, name)
    assert stored is not None and stored.simulator_version == "paper-v1" and stored.execution_enabled is False
    stop_replay(session, name, WHEN)
    assert step(session, name, WHEN).processed == 0
    return snapshot(session, account.account_id)


def _blocks(session: Session) -> None:
    session.add(
        Block(block_number=BLOCK, block_hash="replay-clock-0", block_time=WHEN, spec_version=491, source="backfill")
    )
    session.add(
        Block(
            block_number=BLOCK + 1,
            block_hash="replay-clock-1",
            block_time=WHEN + timedelta(seconds=12),
            spec_version=491,
            source="backfill",
        )
    )
    session.flush()


def _market(session: Session) -> SubnetLifecycle:
    first = SubnetLifecycle(netuid=9101, registered_at_block=BLOCK, mechanism=1, market_kind="alpha_amm", first_seen_block=BLOCK)
    second = SubnetLifecycle(netuid=9102, registered_at_block=BLOCK, mechanism=1, market_kind="alpha_amm", first_seen_block=BLOCK)
    session.add(first)
    session.add(second)
    session.flush()
    session.add(
        SubnetPoolSnapshot(
            block_number=BLOCK,
            lifecycle_id=first.id,
            tao_reserve_rao=1_000 * TAO,
            alpha_reserve_rao=1_000_000,
            spot_price_rao=5_000_000,
        )
    )
    marker = session.get(StrategyCheckpoint, CONSUMER)
    if marker is None:
        session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=BLOCK, updated_at=WHEN))
    elif marker.watermark_block is None or marker.watermark_block < BLOCK:
        marker.watermark_block = BLOCK
    session.add(
        LiquidityEstimate(
            lifecycle_id=first.id,
            block_number=BLOCK,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version="paper-v1",
            output_rao=ALPHA,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(
        LiquidityEstimate(
            lifecycle_id=first.id,
            block_number=BLOCK + 1,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version="paper-v1",
            output_rao=999_999,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(MarketRegime(scope="subnet", lifecycle_id=first.id, as_of_block=BLOCK, model_version="paper-v1", label="sideways"))
    left, right = sorted((first.id, second.id))
    session.add(
        SubnetCorrelation(
            lifecycle_a=left,
            lifecycle_b=right,
            basis="alpha_tao",
            window="24h",
            as_of_block=BLOCK,
            method="pearson",
            observations=30,
            coefficient=Decimal("0"),
            model_version="paper-v1",
        )
    )
    session.flush()
    return first


def _signal(session: Session, lifecycle: SubnetLifecycle, signal_id: str) -> StrategySignal:
    strategy = session.get(Strategy, "replay_probe")
    if strategy is None:
        strategy = Strategy(id="replay_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED")
        session.add(strategy)
        session.flush()
        version = StrategyVersion(strategy_id=strategy.id, version="0", code_hash="probe", config_hash="probe", created_at=WHEN)
        session.add(version)
        session.flush()
        run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=BLOCK, status="completed")
        session.add(run)
        session.flush()
    else:
        version = session.scalar(select(StrategyVersion).where(StrategyVersion.strategy_id == strategy.id))
    signal = StrategySignal(
        signal_id=signal_id,
        run_id=session.scalar(select(StrategyRun.id).where(StrategyRun.version_id == version.id)),
        version_id=version.id,
        lifecycle_id=lifecycle.id,
        netuid=lifecycle.netuid,
        action="BUY",
        signal_score=None,
        score_is_probability=False,
        as_of_block=BLOCK,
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
