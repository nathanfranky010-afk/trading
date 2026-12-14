"""Momentum and mean reversion on constructed closes. A short series does not signal."""

from datetime import datetime, timezone
from decimal import Decimal
import json

import pytest

from app.core.errors import ConfigError
from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, StrategyContext, SubnetIdentity
from app.strategy.mean_reversion import INVALIDATION_EXIT, RECOVERY_EXIT, MeanReversionStrategy, zscore
from app.strategy.momentum import MomentumStrategy
from app.strategy.schema import normalize

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(
    closes: tuple[int | None, ...],
    volumes: tuple[int | None, ...] = (),
    flow: int | None = 1,
    regime: str | None = "range_bound",
    held: int | None = None,
) -> StrategyContext:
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
    observed = held is not None
    holdings = {1: held} if held is not None else None
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=10,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="closes",
            tao_reserve_rao=10,
            alpha_reserve_rao=20,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        ),
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=True, observed=observed, alpha_rao_by_lifecycle=holdings),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        closes_rao=closes,
        volumes_rao=volumes,
        net_flow_rao=flow,
        regime=regime,
    )


def test_momentum_fixtures() -> None:
    strategy = MomentumStrategy()
    strategy.validate_config({})
    rising = tuple(range(1, 41))
    volumes = (10,) * 39 + (20,)
    assert strategy.evaluate(_context(rising, volumes, flow=1)).action == "BUY"
    flat = tuple(5 for _ in range(40))
    assert strategy.evaluate(_context(flat, volumes, flow=1)).reasons == ("flat",)
    falling = tuple(range(40, 0, -1))
    assert strategy.evaluate(_context(falling, volumes, flow=1, held=5)).action == "SELL"
    assert strategy.evaluate(_context(falling, volumes, flow=1)).reasons == ("exit_without_position",)
    assert strategy.evaluate(_context(rising[:10], (10,) * 10, flow=1)).reasons == ("warmup",)
    assert strategy.evaluate(_context(rising, (10,) * 39 + (0,), flow=1)).reasons == ("zero_volume",)
    assert strategy.evaluate(_context(rising[:-1] + (None,), volumes, flow=1)).blocked_reason == "missing:close"


def test_reversion_boundaries_and_regime() -> None:
    strategy = MeanReversionStrategy()
    strategy.validate_config({"lookback": 3})
    assert zscore([1, 2, 3], 0) == Decimal("-2")
    assert zscore([1, 2, 3], 2) is not None
    assert zscore([5, 5, 5], 5) is None
    priors = (1, 2, 3)
    assert strategy.evaluate(_context(priors + (0,), regime="range_bound", flow=0)).action == "BUY"
    assert strategy.evaluate(_context(priors + (-1,), regime="range_bound", flow=0)).blocked_reason == "z_invalidate"
    assert strategy.evaluate(_context(priors + (0,), regime="bearish", flow=1)).blocked_reason == "regime"
    assert strategy.evaluate(_context((5, 5, 5, 5), regime="range_bound", flow=0)).reasons == ("zero_variance",)
    assert strategy.evaluate(_context((1, 2), regime="range_bound", flow=0)).reasons == ("warmup",)
    held_exit = strategy.evaluate(_context(priors + (2,), regime="range_bound", flow=0, held=4))
    assert held_exit.action == "SELL"


def test_invalidation_challenger_changes_exits_not_entries_or_historical_config_hashes():
    original = MeanReversionStrategy()
    candidate = MeanReversionStrategy()
    old_hash = original.validate_config({"lookback": 3})
    assert original.validate_config({"lookback": 3, "exit_policy": RECOVERY_EXIT}) == old_hash
    assert "exit_policy" not in json.loads(old_hash)
    parameters = {"lookback": 3, "exit_policy": INVALIDATION_EXIT}
    assert candidate.validate_config(parameters) == normalize("mean_reversion", parameters).canonical != old_hash
    # Prior mean 12, sample SD 1. Positive prices, exactly at the -3 threshold.
    invalidated = (11, 12, 13, 9)
    for held in (None, 0):
        assert candidate.evaluate(_context(invalidated, held=held)).action == "BLOCKED"
        assert candidate.evaluate(_context((11, 12, 13, 10), held=held)).action == "BUY"
    for regime, flow in [("range_bound", 1), ("bearish", -1), (None, None)]:
        context = _context(invalidated, held=2, regime=regime, flow=flow)
        stopped = original.evaluate(context)
        assert stopped.action == "SELL" and stopped.reasons == ("reversion_stop",)
        decision = candidate.evaluate(context)
        assert decision.action == "SELL" and decision.reasons == ("reversion_invalidated",)
        assert decision.factors[0].value == Decimal("-3")
    held_open = MeanReversionStrategy()
    held_open.validate_config({"lookback": 3, "stop_enabled": False})
    assert "stop_enabled" in json.loads(held_open.validate_config({"lookback": 3, "stop_enabled": False}))
    assert held_open.evaluate(_context(invalidated, held=2)).blocked_reason == "z_invalidate"
    assert held_open.validate_config({"lookback": 3}) == old_hash
    assert candidate.evaluate(_context((11, None, 13, 9), held=2)).action == "BLOCKED"
    assert candidate.evaluate(_context((12, 12, 12, 9), held=2)).action == "NO_SIGNAL"
    assert candidate.evaluate(_context((11, 12, 13, 12), held=2)).reasons == ("reversion_exit",)
    with pytest.raises(ConfigError, match="exit_policy"):
        normalize("mean_reversion", {"exit_policy": "unknown"})
