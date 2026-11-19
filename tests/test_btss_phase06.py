"""Flow and whale rules on constructed trades. Emissions and transfers are not buys."""

from datetime import datetime, timezone

from app.strategy.capital_flow import CapitalFlowStrategy
from app.strategy.contracts import (
    FlowTrade,
    FlowWindow,
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    SubnetIdentity,
    WhaleTrade,
)
from app.strategy.whale import WhaleStrategy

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
    held = kwargs.pop("held", None)
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=10,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="trades",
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
            alpha_rao_by_lifecycle=None if held is None else {1: held},  # type: ignore[dict-item]
        ),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        **kwargs,  # type: ignore[arg-type]
    )


def _window(interval: str, net: int, previous: int, delta: int, trades: tuple[FlowTrade, ...]) -> FlowWindow:
    return FlowWindow(interval, net, 1_000, delta, previous, trades)


def test_flow_emissions_missing_and_reconcile() -> None:
    strategy = CapitalFlowStrategy()
    strategy.validate_config({})
    buy = FlowTrade("alpha_buy", tao_net_rao=300, tao_gross_rao=303)
    confirmed = (
        _window("15m", 300, 100, 300, (buy,)),
        _window("1h", 500, 200, 500, (FlowTrade("alpha_buy", tao_net_rao=500, tao_gross_rao=503),)),
    )
    assert strategy.evaluate(_context(flow_windows=confirmed)).action == "BUY"
    emissions = (
        _window("15m", 0, 0, 400, ()),
        _window("1h", 0, 0, 400, ()),
    )
    assert strategy.evaluate(_context(flow_windows=emissions)).reasons == ("emissions_only",)
    assert strategy.evaluate(_context(flow_windows=confirmed[:1])).blocked_reason == "missing:1h"
    transfer = _window("15m", 300, 100, 300, (FlowTrade("stake_transfer", tao_gross_rao=300),))
    assert strategy.evaluate(_context(flow_windows=(transfer, confirmed[1]))).blocked_reason == "reconcile"


def test_whale_ignores_failed_duplicate_and_transfer() -> None:
    strategy = WhaleStrategy()
    strategy.validate_config({})
    buys = (
        WhaleTrade("alpha_buy", "alice", 1, tao_net_rao=100, tao_gross_rao=101),
        WhaleTrade("alpha_buy", "alice", 2, tao_net_rao=100, tao_gross_rao=101),
    )
    decision = strategy.evaluate(_context(whale_trades=buys, opening_reserve_rao=1_000, net_flow_rao=1))
    assert decision.action == "BUY"
    assert "intent" not in " ".join(decision.reasons)
    assert strategy.evaluate(_context(whale_trades=buys, opening_reserve_rao=1_000)).blocked_reason == "missing:confirmation"
    transfer = tuple(WhaleTrade("stake_transfer", "alice", index, tao_gross_rao=500) for index in (1, 2))
    failed = tuple(WhaleTrade("alpha_buy", "alice", index, tao_net_rao=100, tao_gross_rao=101, failed=True) for index in (1, 2))
    duplicate = (buys[0], buys[0])
    separate = (
        WhaleTrade("alpha_buy", "alice", 1, tao_net_rao=100, tao_gross_rao=101),
        WhaleTrade("alpha_buy", "bob", 2, tao_net_rao=100, tao_gross_rao=101),
    )
    for rows in (transfer, failed, duplicate, separate):
        assert strategy.evaluate(_context(whale_trades=rows, opening_reserve_rao=1_000, net_flow_rao=1)).action == "NO_SIGNAL"
    sells = (
        WhaleTrade("alpha_sell", "alice", 3, tao_gross_rao=80),
        WhaleTrade("alpha_sell", "alice", 4, tao_gross_rao=80),
    )
    assert strategy.evaluate(_context(whale_trades=sells, opening_reserve_rao=1_000, net_flow_rao=-1, held=4)).action == "SELL"
