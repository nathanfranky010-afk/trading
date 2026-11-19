"""The machine-learning gate stays closed. A future row is not part of training."""

from datetime import datetime, timezone

import pytest

from app.core.errors import ConfigError
from app.strategy.contracts import (
    FeatureSnapshot,
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    SubnetIdentity,
    signal_from,
)
from app.strategy.ml import GATE_FAILURES, MachineLearningStrategy, SampleRow, chronological_split, fit_baseline

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(version: str | None) -> StrategyContext:
    features = ()
    if version is not None:
        features = (
            FeatureSnapshot(
                lifecycle_id=1,
                name="spot",
                value=None,
                as_of_block=10,
                feature_version=version,
                available_at=None,
                observed_at=WHEN,
                source_id="features",
                quality="incomplete",
            ),
        )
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
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=10,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="ml",
            tao_reserve_rao=None,
            alpha_reserve_rao=None,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        ),
        features=features,
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=True, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="config",
        input_version="v0",
    )


def test_machine_learning_stays_disabled() -> None:
    strategy = MachineLearningStrategy()
    strategy.validate_config({})
    with pytest.raises(ConfigError):
        strategy.validate_config({"enabled": True})
    first = strategy.evaluate(_context(None))
    second = strategy.evaluate(_context(None))
    assert first == second
    assert first.blocked_reason == "data_gate"
    assert first.factors == ()
    signal = signal_from(strategy.name, strategy.version, _context(None), first)
    assert signal.validation_status == "UNVALIDATED"
    assert signal.execution_enabled is False
    strategy.validate_config({"feature_schema": "features-v1"})
    assert strategy.evaluate(_context("features-v2")).blocked_reason == "feature_version"
    with pytest.raises(ConfigError, match="data gate"):
        fit_baseline((SampleRow(1),), "features-v1")
    rows = tuple(SampleRow(block) for block in (1, 7, 8, 10, 11))
    train, test = chronological_split(rows, train_end=10, embargo=2, test_start=10)
    assert [row.block_number for row in train] == [1, 7]
    assert [row.block_number for row in test] == [10, 11]
    with pytest.raises(ConfigError):
        chronological_split(rows, train_end=10, embargo=2, test_start=9)
    assert "spot_or_execution_prices_absent" in GATE_FAILURES
