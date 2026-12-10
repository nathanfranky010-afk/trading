"""One validated buy and sell on a fixture range. The transaction rolls back. Job 1 is not touched."""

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
from app.database.models.btps import PaperEntry, PaperFill, PaperOrder
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.churn import min_hold_blocks
from app.paper.readiness import historical_ready
from app.paper.signal import propose
from app.risk.decision import Policy
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, validate_signal

WHEN = datetime(2026, 11, 25, 14, 0, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO
ALPHA = 1_000
BLOCK = 9_610_000
POLICY = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
RETURNS = (Decimal("0.01"), Decimal("-0.01"))


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_validation_then_a_buy_and_a_sell_reconcile() -> None:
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
            _range(session)
            assert historical_ready(session, BLOCK, BLOCK + 2, min_blocks=3) == (True, "ready")
            assert historical_ready(session, BLOCK, BLOCK + 3, min_blocks=1) == (False, "gap")
            assert session.get(CollectionCheckpoint, "live_blocks") is None
            lifecycle = _market(session)
            signal = _order(session, lifecycle, "paper-buy", "BUY")
            account = open_account(session, "paper-round-trip", 100 * TAO, WHEN)
            grant = authorize(session, "HISTORICAL_REPLAY", account.account_id, "round-trip")
            assert grant.execution_enabled is False
            refused = propose(
                session, POLICY, account.account_id, signal.signal_id, WHEN, SIZE, RETURNS, authorization=grant
            )
            assert refused.reason == "unvalidated"
            assert session.scalar(select(func.count()).select_from(PaperFill)) == 0
            with pytest.raises(ConfigError, match="operator"):
                validate_signal(session, signal.signal_id, "  ", WHEN + timedelta(minutes=5), WHEN)
            approve_strategy(session, signal.version_id, "research-operator", "fixture coverage", WHEN)
            validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
            again = validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
            assert again.validation_status == "VALIDATED"
            assert again.execution_enabled is False
            bought = propose(
                session, POLICY, account.account_id, signal.signal_id, WHEN, SIZE, RETURNS, authorization=grant
            )
            assert bought.decision is not None and bought.decision.verdict == "APPROVE"
            held = snapshot(session, account.account_id)
            assert held.tao_rao == 90 * TAO
            assert held.alpha_rao == {lifecycle.id: ALPHA}
            sell = _order(session, lifecycle, "paper-sell", "SELL")
            sell_block = BLOCK + min_hold_blocks()
            sell.as_of_block = sell_block
            session.add(
                Block(
                    block_number=sell_block,
                    block_hash="paper-ready-sell",
                    block_time=WHEN,
                    spec_version=491,
                    source="backfill",
                )
            )
            session.add(
                LiquidityEstimate(
                    lifecycle_id=lifecycle.id,
                    block_number=sell_block,
                    direction="alpha_to_tao",
                    size_rao=ALPHA,
                    model_version="paper-v1",
                    output_rao=9 * TAO,
                    slippage_rao=0,
                    stale=False,
                )
            )
            session.get(StrategyCheckpoint, CONSUMER).watermark_block = sell_block
            session.flush()
            validate_signal(session, sell.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
            sold = propose(
                session, POLICY, account.account_id, sell.signal_id, WHEN, ALPHA, RETURNS, authorization=grant
            )
            assert sold.decision is not None and sold.decision.verdict == "APPROVE"
            flat = snapshot(session, account.account_id)
            assert flat.tao_rao == 99 * TAO
            assert flat.alpha_rao.get(lifecycle.id, 0) == 0
            assert flat.execution_enabled is False
            buys = session.scalar(
                select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "buy")
            )
            sells = session.scalar(
                select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "sell")
            )
            assert buys == 1 and sells == 1
            stored = session.scalars(select(PaperOrder).where(PaperOrder.account_id == account.account_id)).all()
            assert stored
            assert {row.mode for row in stored} == {"HISTORICAL_REPLAY"}
            assert {row.run_id for row in stored} == {"round-trip"}
            assert all(row.execution_enabled is False for row in stored)
            transaction.rollback()
    finally:
        engine.dispose()


def _range(session: Session) -> None:
    for offset in range(3):
        session.add(
            Block(
                block_number=BLOCK + offset,
                block_hash=f"paper-ready-{offset}",
                block_time=WHEN,
                spec_version=491,
                source="backfill",
            )
        )
    session.flush()


def _market(session: Session) -> SubnetLifecycle:
    first = SubnetLifecycle(
        netuid=9001,
        registered_at_block=BLOCK,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=BLOCK,
    )
    second = SubnetLifecycle(
        netuid=9002,
        registered_at_block=BLOCK,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=BLOCK,
    )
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
    session.add(
        StrategyCheckpoint(consumer=CONSUMER, watermark_block=BLOCK, updated_at=WHEN)
    )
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
            block_number=BLOCK,
            direction="alpha_to_tao",
            size_rao=ALPHA,
            model_version="paper-v1",
            output_rao=9 * TAO,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(
        MarketRegime(scope="subnet", lifecycle_id=first.id, as_of_block=BLOCK, model_version="paper-v1", label="sideways")
    )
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


def _order(session: Session, lifecycle: SubnetLifecycle, signal_id: str, action: str) -> StrategySignal:
    strategy = session.get(Strategy, "paper_probe")
    if strategy is None:
        strategy = Strategy(id="paper_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED")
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
        run = session.scalar(select(StrategyRun).where(StrategyRun.version_id == version.id))
    signal = StrategySignal(
        signal_id=signal_id,
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=lifecycle.id,
        netuid=lifecycle.netuid,
        action=action,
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
