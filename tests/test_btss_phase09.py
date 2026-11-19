"""Regime labels switch only after they persist. A later block cannot change the current label."""

from datetime import datetime, timezone
from decimal import Decimal

from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, RegimeObservation, StrategyContext, SubnetIdentity
from app.strategy.regime import RegimeFilter

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(history: tuple[RegimeObservation, ...], target: str | None) -> StrategyContext:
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
            source_id="regime",
            tao_reserve_rao=10,
            alpha_reserve_rao=20,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        ),
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=True, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        regime_history=history,
        target_strategy=target,
    )


def _label(block: int, label: str, confidence: Decimal | None = None, quality: str = "complete") -> RegimeObservation:
    return RegimeObservation(block, label, confidence, quality)  # type: ignore[arg-type]


def test_regime_is_causal_and_unknown_blocks() -> None:
    regime = RegimeFilter()
    regime.validate_config({})
    bearish = (_label(8, "bearish"), _label(9, "bearish"), _label(10, "bullish"), _label(11, "bullish"))
    held = regime.evaluate(_context(bearish, "momentum"))
    assert held.blocked_reason == "incompatible"
    assert held.reasons[-1] == "bearish"
    switched = (_label(8, "bullish"), _label(9, "bullish"), _label(11, "bearish"))
    allowed = regime.evaluate(_context(switched, "momentum"))
    assert allowed.reasons == ("compatible", "bullish")
    assert allowed.factors[0].value is None
    conflict = (_label(8, "bullish"), _label(8, "bearish"), _label(9, "bullish"), _label(9, "bearish"))
    assert regime.evaluate(_context(conflict, "momentum")).reasons[-1] == "bearish"
    unknown = (_label(8, "uncertain", Decimal("0.2")), _label(9, "uncertain", Decimal("0.2")))
    blocked = regime.evaluate(_context(unknown, "mean_reversion"))
    assert blocked.blocked_reason == "unknown"
    assert blocked.factors[0].value == Decimal("0.2")
    assert regime.evaluate(_context(unknown, "capital_flow")).reasons[0] == "not_required"
