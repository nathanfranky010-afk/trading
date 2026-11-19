"""Replay uses the same strategy code. A later candle does not change the earlier decision."""

from datetime import datetime, timezone
from pathlib import Path

from app.strategy.baselines import BuyAndHold, HoldTao
from app.strategy.breakout import BreakoutStrategy
from app.strategy.contracts import CandleBar, MarketSnapshot, PortfolioSnapshot, StrategyContext, SubnetIdentity
from app.strategy.handoff import STATEMENT, write_manifest
from app.strategy.replay import point_in_time, replay

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(candles: tuple[CandleBar, ...], block: int, kind: str = "alpha_amm", held: int | None = None) -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle_id=1,
        netuid=0 if kind == "root" else 1,
        mechanism=0 if kind == "root" else 1,
        market_kind=kind,
        registered_at_block=0 if kind == "root" else 1,
        ended_block=None,
        network="finney",
        spec_version=491,
        block_number=block,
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
            block_number=block,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="replay",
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
        as_of_block=block,
        as_of=WHEN,
        config_hash="config",
        input_version="v0",
        candles=candles,
        net_flow_rao=1,
    )


def _bar(block: int, high: int, close: int, volume: int = 10) -> CandleBar:
    return CandleBar("spot", high, close, close, volume, False, block)


def test_replay_hides_the_later_bar_and_repeats(tmp_path: Path) -> None:
    strategy = BreakoutStrategy()
    strategy.validate_config({"lookback": 2})
    candles = (_bar(1, 10, 10), _bar(2, 10, 10), _bar(3, 12, 12, 20))
    early = _context(candles, 2)
    later = _context(candles, 3)
    assert len(point_in_time(early).candles) == 2
    first = replay(strategy, early)
    second = replay(strategy, early)
    assert first.signal_id == second.signal_id
    assert first.decision == second.decision
    assert first.decision.reasons == ("warmup",)
    assert first.execution_enabled is False
    assert first.validation_status == "UNVALIDATED"
    assert replay(strategy, later).decision.action == "BUY"
    hold = HoldTao()
    assert replay(hold, early).decision.action == "HOLD"
    buyer = BuyAndHold()
    assert buyer.evaluate(early).action == "BUY"
    assert buyer.evaluate(_context(candles, 2, held=4)).action == "HOLD"
    assert buyer.evaluate(_context(candles, 2, kind="root")).blocked_reason == "lifecycle_not_tradable"
    manifest = write_manifest(tmp_path)
    assert manifest["statement"] == STATEMENT
    assert manifest["execution_enabled"] is False
    assert json_baselines(tmp_path) == ["hold_tao", "buy_and_hold", "momentum"]


def json_baselines(directory: Path) -> list[str]:
    import json

    return json.loads((directory / "manifest.json").read_text(encoding="utf-8"))["baselines"]
