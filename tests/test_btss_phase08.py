"""Quote fixtures for liquidity. Relative value stays long-only and names a missing short."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, PriceLeg, QuoteEstimate, StrategyContext, SubnetIdentity
from app.strategy.liquidity import LiquidityStrategy
from app.strategy.relative_value import RelativeValueStrategy

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(**kwargs: object) -> StrategyContext:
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
    reserve = int(kwargs.pop("reserve", 5_000))  # type: ignore[arg-type]
    spot = kwargs.pop("spot", None)
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=10,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="quote",
            tao_reserve_rao=reserve,
            alpha_reserve_rao=reserve,
            spot_price_rao=spot,  # type: ignore[arg-type]
            fee_rate=None,
            quality="incomplete",
        ),
        features=(),
        quotes=kwargs.pop("quotes", ()),  # type: ignore[arg-type]
        portfolio=PortfolioSnapshot(synthetic=True, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        max_price_impact=Decimal("0.02"),
        **kwargs,  # type: ignore[arg-type]
    )


def _quote(direction: str, size: int, output: int, slippage: int, fee: int = 10) -> QuoteEstimate:
    return QuoteEstimate(
        lifecycle_id=1,
        block_number=10,
        direction=direction,  # type: ignore[arg-type]
        size_rao=size,
        output_rao=output,
        fee_rao=fee,
        slippage_rao=slippage,
        price_impact=None,
        model_version="btas-liquidity-v1",
        quoted_at=WHEN,
        quality="complete",
    )


def _leg(lifecycle_id: int, prices: tuple[int, ...], start: datetime, short_available: bool = True) -> PriceLeg:
    stamps = tuple(start + timedelta(hours=index) for index in range(len(prices)))
    return PriceLeg(lifecycle_id, prices, stamps, short_available)


def test_liquidity_uses_quote_output_without_adding_the_fee() -> None:
    strategy = LiquidityStrategy()
    strategy.validate_config({"sizes_rao": [1_000], "min_reserve_rao": 100})
    quotes = (
        _quote("tao_to_alpha", 1_000, 500, 10),
        _quote("alpha_to_tao", 500, 1_100, 5),
    )
    decision = strategy.evaluate(_context(quotes=quotes))
    assert decision.action == "BUY"
    costs = {factor.name: factor.value for factor in decision.factors}
    assert costs["entry_cost_1000"] == Decimal(1000)
    assert costs["net_return_1000"] == Decimal("0.1")
    large = (
        _quote("tao_to_alpha", 10_000, 4_000, 500),
        _quote("alpha_to_tao", 4_000, 9_000, 100),
    )
    strategy.validate_config({"sizes_rao": [1_000, 10_000], "min_reserve_rao": 100})
    assert strategy.evaluate(_context(quotes=quotes + large)).blocked_reason == "impact"
    strategy.validate_config({"sizes_rao": [1_000], "min_reserve_rao": 100})
    assert strategy.evaluate(_context(quotes=quotes, reserve=0, spot=123)).blocked_reason == "reserve"
    withheld = QuoteEstimate(
        lifecycle_id=1,
        block_number=10,
        direction="tao_to_alpha",
        size_rao=1_000,
        output_rao=500,
        fee_rao=10,
        slippage_rao=10,
        price_impact=None,
        model_version="btas-liquidity-v1",
        quoted_at=WHEN,
        quality="withheld",
    )
    assert strategy.evaluate(_context(quotes=(withheld, quotes[1]))).blocked_reason == "stale"


def test_relative_value_is_long_only() -> None:
    strategy = RelativeValueStrategy()
    strategy.validate_config({})
    train_start = WHEN - timedelta(hours=10)
    eval_start = WHEN
    train_a = _leg(1, (10, 20, 30, 40), train_start)
    train_b = _leg(2, (10, 20, 30, 40), train_start)
    eval_a = _leg(1, (12, 20, 1), eval_start)
    eval_b = _leg(2, (10, 20, 30), eval_start)
    decision = strategy.evaluate(
        _context(
            training_a=train_a,
            training_b=train_b,
            eval_a=eval_a,
            eval_b=eval_b,
            scenario_entry_cost_rao=1,
            scenario_exit_cost_rao=1,
            scenario_advantage_rao=10,
        )
    )
    assert decision.action == "BUY"
    assert decision.reasons == ("long_only",)
    assert "arbitrage" not in decision.reasons
    assert decision.factors[-1].name == "weight:cash"
    assert decision.factors[-1].value == Decimal("0.5")
    missing_short = _leg(2, (10, 20, 30), eval_start, short_available=False)
    blocked = strategy.evaluate(
        _context(
            training_a=train_a,
            training_b=train_b,
            eval_a=eval_a,
            eval_b=missing_short,
            scenario_entry_cost_rao=1,
            scenario_exit_cost_rao=1,
            scenario_advantage_rao=10,
        )
    )
    assert blocked.blocked_reason == "short_unavailable"
    shifted = _leg(2, (10, 20, 30), eval_start + timedelta(minutes=1))
    assert strategy.evaluate(_context(training_a=train_a, training_b=train_b, eval_a=eval_a, eval_b=shifted)).blocked_reason == "alignment"
    unstable_a = _leg(1, (10, 20, 30, 5), train_start)
    unstable_b = _leg(2, (10, 20, 30, 40), train_start)
    assert strategy.evaluate(_context(training_a=unstable_a, training_b=unstable_b, eval_a=eval_a, eval_b=eval_b)).blocked_reason == "unstable_beta"
    strategy.validate_config({"min_correlation": "0.99"})
    weak_a = _leg(1, (10, 100, 11, 101), train_start)
    weak_b = _leg(2, (10, 11, 100, 101), train_start)
    assert strategy.evaluate(_context(training_a=weak_a, training_b=weak_b, eval_a=eval_a, eval_b=eval_b)).blocked_reason == "broken"
