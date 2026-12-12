"""The quote hold waits only for a buy paper will actually request."""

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

from app.config.loader import environment_value, project_root
from app.database.models import Block, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperAttempt
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account
from app.paper.boundary import authorize
from app.paper.quotes import (
    QUOTE_HOLD_BLOCKS,
    QUOTE_HOLD_PASSES,
    note_quote_hold,
    quote_hold_decision,
    quote_hold_progress,
    reset_quote_holds,
)
from app.paper.worker import arm, run_once
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, validate_signal

pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


WHEN = datetime(2026, 12, 8, 7, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO


def test_a_buy_paper_will_not_quote_does_not_wait() -> None:
    assert quote_hold_decision(quotable=False, passes_waited=0, blocks_waited=0) == "proceed"
    assert quote_hold_decision(quotable=True, passes_waited=0, blocks_waited=0) == "wait"
    assert quote_hold_decision(quotable=True, passes_waited=QUOTE_HOLD_PASSES, blocks_waited=0) == "release"
    assert quote_hold_decision(quotable=True, passes_waited=1, blocks_waited=QUOTE_HOLD_BLOCKS) == "release"


def test_the_block_cap_counts_watermark_movement_since_the_hold_started() -> None:
    reset_quote_holds()
    assert quote_hold_progress(1, "sig", 1000) == (0, 0)
    note_quote_hold(1, "sig", 1000)
    passes, blocks = quote_hold_progress(1, "sig", 1000 + QUOTE_HOLD_BLOCKS)
    assert quote_hold_decision(quotable=True, passes_waited=passes, blocks_waited=blocks) == "release"
    reset_quote_holds()


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _engine(url: str):
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def test_an_outside_universe_buy_is_rejected_without_waiting_for_a_quote() -> None:
    reset_quote_holds()
    url = _url()
    engine = _engine(url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            block, account_id, worker = _ready(session, "hold-outside", correlated=False)
            before = worker.last_block
            result = run_once(session, account_id, limit=5)
            attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.account_id == account_id))
            assert result.processed == 1
            assert attempt is not None and attempt.reason == "outside_universe"
            assert worker.last_block == block
            assert worker.last_block != before
            assert worker.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()
        reset_quote_holds()


def test_a_quotable_buy_waits_then_records_no_quote() -> None:
    reset_quote_holds()
    url = _url()
    engine = _engine(url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            block, account_id, worker = _ready(session, "hold-quote", correlated=True)
            cursor = worker.last_block
            for _ in range(QUOTE_HOLD_PASSES):
                result = run_once(session, account_id, limit=5)
                assert result.processed == 0
                assert worker.last_block == cursor
                assert session.scalar(select(func.count()).select_from(PaperAttempt).where(PaperAttempt.account_id == account_id)) == 0
            released = run_once(session, account_id, limit=5)
            attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.account_id == account_id))
            assert released.processed == 1
            assert attempt is not None and attempt.reason == "no_quote"
            assert worker.last_block == block
            assert worker.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()
        reset_quote_holds()


def _ready(session: Session, name: str, *, correlated: bool) -> tuple[int, int, object]:
    head = int(session.scalar(select(func.max(StrategySignal.as_of_block))) or 0)
    block = head + 3
    if session.get(Block, block) is None:
        session.add(
            Block(
                block_number=block,
                block_hash=f"{name}-{block}",
                block_time=WHEN,
                spec_version=493,
                source="backfill",
            )
        )
        session.flush()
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
    session.add(
        SubnetPoolSnapshot(
            block_number=block,
            lifecycle_id=first.id,
            tao_reserve_rao=1_000 * TAO,
            alpha_reserve_rao=1_000_000,
            spot_price_rao=5_000_000,
        )
    )
    if correlated:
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
    strategy = Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED")
    session.add(strategy)
    session.flush()
    version = StrategyVersion(strategy_id=strategy.id, version="0", code_hash=name, config_hash=name, created_at=WHEN)
    session.add(version)
    session.flush()
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=block, status="completed")
    session.add(run)
    session.flush()
    signal = StrategySignal(
        signal_id=f"{name}-buy",
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=first.id,
        netuid=first.netuid,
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
        input_version=name,
    )
    session.add(signal)
    session.flush()
    approve_strategy(session, version.id, "research-operator", "hold fixture", WHEN)
    validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN)
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    if checkpoint is None:
        session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=block, updated_at=WHEN))
    else:
        checkpoint.watermark_block = block
        checkpoint.updated_at = WHEN
    account = open_account(session, name, 100 * TAO, WHEN)
    authorize(session, "REALTIME_PAPER", account.account_id, f"{name}-run")
    worker = arm(session, account.account_id, SIZE, Decimal("0.01"), Decimal("0.05"), WHEN)
    worker.last_block = head
    worker.last_signal_id = "\uffff"
    session.flush()
    return block, account.account_id, worker
