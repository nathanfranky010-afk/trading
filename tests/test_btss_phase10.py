"""Fusion boundaries are exact. A liquidity failure outranks a perfect score."""

from datetime import datetime, timezone
from decimal import Decimal

from app.strategy.contracts import FusionFactor, MarketSnapshot, PortfolioSnapshot, StrategyContext, SubnetIdentity
from app.strategy.fusion import FusionStrategy, rank

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)
_NAMES = ("price_momentum", "capital_flow", "whale_behavior", "volume", "technical", "liquidity")


def _context(value: Decimal | None, held: int | None = None, failed: bool = False, extra: tuple[FusionFactor, ...] = ()) -> StrategyContext:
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
    factors = tuple(FusionFactor(name, value) for name in _NAMES) + extra
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=10,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="fusion",
            tao_reserve_rao=10,
            alpha_reserve_rao=20,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        ),
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(
            synthetic=True,
            observed=held is not None,
            alpha_rao_by_lifecycle=None if held is None else {1: held},
        ),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        fusion_factors=factors,
        liquidity_failed=failed,
    )


def test_fusion_boundaries_veto_and_rank() -> None:
    strategy = FusionStrategy()
    strategy.validate_config({})
    assert strategy.evaluate(_context(Decimal(80))).reasons[0] == "strong_buy"
    assert strategy.evaluate(_context(Decimal(65))).reasons[0] == "buy"
    assert strategy.evaluate(_context(Decimal(40))).action == "HOLD"
    assert strategy.evaluate(_context(Decimal(20), held=4)).action == "SELL"
    assert strategy.evaluate(_context(Decimal(0), held=4)).reasons[0] == "strong_sell"
    assert strategy.evaluate(_context(Decimal(0))).reasons[0] == "exit_without_position"
    perfect = strategy.evaluate(_context(Decimal(100), failed=True))
    assert perfect.blocked_reason == "veto"
    assert "probability" not in perfect.reasons
    low = strategy.evaluate(_context(Decimal(40)))
    high = strategy.evaluate(_context(Decimal(50)))
    assert high.factors[0].value > low.factors[0].value
    assert strategy.evaluate(_context(None)).blocked_reason == "missing:price_momentum"
    duplicate = _context(Decimal(80), extra=(FusionFactor("price_momentum", Decimal(80)),))
    assert strategy.evaluate(duplicate).blocked_reason == "duplicate"
    assert rank(((5, Decimal(1)), (2, Decimal(1)), (3, Decimal(2)))) == (3, 2, 5)
    strategy.validate_config({"optional": ["technical"]})
    partial = tuple(FusionFactor(name, Decimal(100)) for name in _NAMES if name != "technical")
    base = _context(Decimal(100))
    covered = strategy.evaluate(
        StrategyContext(
            identity=base.identity,
            market=base.market,
            features=(),
            quotes=(),
            portfolio=base.portfolio,
            as_of_block=10,
            as_of=WHEN,
            config_hash="ignored",
            input_version="v0",
            fusion_factors=partial,
        )
    )
    assert covered.factors[0].value == Decimal(100)
    assert covered.factors[1].value == Decimal("0.9")
