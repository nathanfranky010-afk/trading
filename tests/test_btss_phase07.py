"""Breakout excludes the current bar. Rotation keeps cash and breaks ties by lifecycle id."""

from datetime import datetime, timezone
from decimal import Decimal

from app.strategy.breakout import BreakoutStrategy
from app.strategy.contracts import (
    CandleBar,
    MarketSnapshot,
    PortfolioSnapshot,
    RotationCandidate,
    StrategyContext,
    SubnetIdentity,
)
from app.strategy.rotation import RotationStrategy

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(**kwargs: object) -> StrategyContext:
    held = kwargs.pop("held", None)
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
            source_id="candles",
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
            alpha_rao_by_lifecycle=None if held is None else held,  # type: ignore[arg-type]
        ),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        **kwargs,  # type: ignore[arg-type]
    )


def _bar(high: int, close: int, volume: int = 10, source: str = "spot", stale: bool = False) -> CandleBar:
    return CandleBar(source, high, close, close, volume, stale)


def _row(lifecycle_id: int, strength: str, **overrides: object) -> RotationCandidate:
    values: dict[str, object] = {
        "lifecycle_id": lifecycle_id,
        "netuid": lifecycle_id,
        "market_kind": "alpha_amm",
        "ended_block": None,
        "reused": False,
        "inferred": False,
        "relative_strength": Decimal(strength),
        "flow_ratio": Decimal("0.1"),
        "volume_rao": 10,
        "entry_cost_rao": 1,
        "exit_cost_rao": 1,
        "advantage_rao": 10,
        "risk_penalty": Decimal("0"),
    }
    values.update(overrides)
    return RotationCandidate(**values)  # type: ignore[arg-type]


def test_breakout_excludes_current_bar_wick_and_stale() -> None:
    strategy = BreakoutStrategy()
    strategy.validate_config({"lookback": 2})
    base = (_bar(10, 10), _bar(10, 10))
    entry = strategy.evaluate(_context(candles=base + (_bar(12, 12, 20),), net_flow_rao=1))
    assert entry.action == "BUY"
    assert entry.factors[0].value == Decimal(10)
    wick = strategy.evaluate(_context(candles=base + (_bar(12, 10, 20),), net_flow_rao=1))
    assert wick.reasons == ("wick",)
    stale = strategy.evaluate(_context(candles=base + (_bar(12, 12, 20, stale=True),), net_flow_rao=1))
    assert stale.blocked_reason == "stale"
    mixed = base + (_bar(12, 12, 20, source="execution"),)
    assert strategy.evaluate(_context(candles=mixed, net_flow_rao=1)).blocked_reason == "mixed_candles"
    failed = (_bar(10, 10), _bar(10, 10), _bar(12, 12), _bar(11, 10))
    assert strategy.evaluate(_context(candles=failed, net_flow_rao=1, held={1: 4})).action == "SELL"
    assert strategy.evaluate(_context(candles=base, net_flow_rao=1)).reasons == ("warmup",)


def test_rotation_tie_cash_and_missing_universe() -> None:
    strategy = RotationStrategy()
    strategy.validate_config({"top_n": 1})
    low = _row(2, "1")
    high = _row(5, "1")
    first = strategy.evaluate(_context(rotation_candidates=(high, low), evaluation_interval="4h", held={}))
    assert first.action == "BUY"
    assert first.factors[0].name == "weight:2"
    assert first.factors[1].name == "weight:cash"
    assert first.factors[0].value == Decimal("0.5")
    tied = strategy.evaluate(_context(rotation_candidates=(high, low), evaluation_interval="4h", held={5: 1}))
    assert tied.reasons == ("unchanged",)
    ended = _row(1, "9", ended_block=4)
    assert strategy.evaluate(_context(rotation_candidates=(ended, low), evaluation_interval="4h", held={})).factors[0].name == "weight:2"
    reused = _row(3, "9", reused=True)
    assert strategy.evaluate(_context(rotation_candidates=(reused, low), evaluation_interval="4h", held={})).factors[0].name == "weight:2"
    costly = _row(4, "9", advantage_rao=2)
    assert strategy.evaluate(_context(rotation_candidates=(costly, low), evaluation_interval="4h", held={})).factors[0].name == "weight:2"
    assert strategy.evaluate(_context(rotation_candidates=(), evaluation_interval="4h")).blocked_reason == "missing:universe"
    missing = _row(6, "1", relative_strength=None)
    assert strategy.evaluate(_context(rotation_candidates=(missing,), evaluation_interval="4h")).blocked_reason == "missing:universe"
