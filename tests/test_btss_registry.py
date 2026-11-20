"""Invalid config fails before evaluation. The BTSS watermark does not move live_blocks."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint
from app.database.models.btss import StrategyCheckpoint
from app.strategy.contracts import (
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    StrategyDecision,
    SubnetIdentity,
)
from app.strategy.protocol import UnconfiguredStrategy
from app.strategy.registry import CONSUMER, Registry, RegistryInterrupted, advance_checkpoint

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


class CountingStrategy(UnconfiguredStrategy):
    name = "counting"
    version = "0"
    lookback = 0

    def __init__(self) -> None:
        self.calls = 0

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        self.calls += 1
        return super().evaluate(context)


class BoomStrategy(UnconfiguredStrategy):
    name = "boom"
    version = "0"

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        raise RuntimeError("boom")


def _context(**overrides: object) -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle_id=1,
        netuid=1,
        mechanism=1,
        market_kind="alpha_amm",
        registered_at_block=1,
        ended_block=None,
        network="finney",
        spec_version=491,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        quality="complete",
    )
    market = MarketSnapshot(
        lifecycle_id=1,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        source_id="pool:10",
        tao_reserve_rao=10,
        alpha_reserve_rao=20,
        spot_price_rao=None,
        fee_rate=None,
        quality="incomplete",
    )
    base = dict(
        identity=identity,
        market=market,
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="config-empty",
        input_version="v0",
    )
    base.update(overrides)
    return StrategyContext(**base)  # type: ignore[arg-type]


def test_invalid_config_and_ineligibility_skip_evaluation() -> None:
    registry = Registry()
    strategy = CountingStrategy()
    registry.register(strategy)
    with pytest.raises(ConfigError):
        registry.evaluate_one("counting", {"ema": 12}, _context())
    assert strategy.calls == 0
    blocked = registry.evaluate_one("counting", {}, _context(identity=_root()))
    assert blocked is not None
    assert blocked.decision.blocked_reason == "lifecycle_not_tradable"
    assert strategy.calls == 0
    missing_reserve = _context()
    market = missing_reserve.market
    thin = _context(
        market=MarketSnapshot(
            lifecycle_id=market.lifecycle_id,
            block_number=market.block_number,
            block_hash=None,
            event_time=market.event_time,
            available_at=None,
            observed_at=market.observed_at,
            source_id=market.source_id,
            tao_reserve_rao=None,
            alpha_reserve_rao=20,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        )
    )
    withheld = registry.evaluate_one("counting", {}, thin)
    assert withheld is not None
    assert withheld.decision.blocked_reason == "reserve"
    assert strategy.calls == 0


def test_a_disabled_strategy_emits_no_signal_and_one_failure_stays_local() -> None:
    registry = Registry()
    quiet = CountingStrategy()
    quiet.name = "quiet"
    registry.register(quiet, status="DISABLED")
    registry.register(BoomStrategy())
    registry.register(UnconfiguredStrategy())
    with pytest.raises(ConfigError):
        registry.register(UnconfiguredStrategy(), status="VALIDATED")
    assert registry.evaluate_one("quiet", {}, _context()) is None
    assert quiet.calls == 0
    signals, errors = registry.evaluate_all({}, _context())
    assert errors == ("boom",)
    assert signals[0] is None
    assert signals[2] is not None
    assert signals[2].decision.action == "BLOCKED"
    assert signals[2].signal_id == registry.evaluate_one("unconfigured", {}, _context()).signal_id  # type: ignore[union-attr]


def test_checkpoint_resumes_without_moving_ingestion() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            session.connection().exec_driver_sql("DELETE FROM btss.strategy_checkpoints")
            existing = session.get(CollectionCheckpoint, "live_blocks")
            if existing is None:
                session.add(CollectionCheckpoint(stream="live_blocks", last_block=5))
            else:
                existing.last_block = 5
            session.flush()
            with pytest.raises(RegistryInterrupted):
                advance_checkpoint(session, WHEN, stop_after=2)
            checkpoint = session.get(StrategyCheckpoint, CONSUMER)
            ingestion = session.get(CollectionCheckpoint, "live_blocks")
            assert checkpoint is not None and checkpoint.watermark_block == 2
            assert ingestion is not None and ingestion.last_block == 5
            assert advance_checkpoint(session, WHEN) == 5
            assert ingestion.last_block == 5
            ingestion.last_block = 4
            session.flush()
            assert advance_checkpoint(session, WHEN) == 5
            assert ingestion.last_block == 4
            transaction.rollback()
    finally:
        engine.dispose()


def _root() -> SubnetIdentity:
    return SubnetIdentity(
        lifecycle_id=0,
        netuid=0,
        mechanism=0,
        market_kind="root",
        registered_at_block=0,
        ended_block=None,
        network="finney",
        spec_version=491,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        quality="complete",
    )
