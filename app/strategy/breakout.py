"""Breakout research rule. The prior high excludes the current bar. Spot and execution candles are not mixed."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import CandleBar, SignalFactor, StrategyContext, StrategyDecision


class BreakoutStrategy:
    name = "breakout"
    version = "0"
    requires_quote = False

    def __init__(self) -> None:
        self.lookback = 20
        self.volume_ratio_min = Decimal("1.5")

    def validate_config(self, config: dict[str, object]) -> str:
        lookback = int(config.get("lookback", self.lookback))  # type: ignore[arg-type]
        ratio = Decimal(str(config.get("volume_ratio_min", self.volume_ratio_min)))
        if lookback < 1 or ratio <= 0:
            raise ConfigError("breakout lookback and volume ratio must be positive")
        self.lookback = lookback
        self.volume_ratio_min = ratio
        payload = {"lookback": lookback, "volume_ratio_min": format(ratio, "f")}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        candles = context.candles
        if not context.fresh or any(bar.stale for bar in candles):
            return _blocked("stale")
        if len({bar.source for bar in candles}) > 1:
            return _blocked("mixed_candles")
        if context.net_flow_rao is None:
            return _blocked("missing:net_flow")
        if len(candles) < self.lookback + 1:
            return _decision("NO_SIGNAL", "warmup")
        current = candles[-1]
        prior = candles[-(self.lookback + 1) : -1]
        if current.close_rao is None or current.high_rao is None or current.volume_rao is None:
            return _blocked("missing:close")
        if any(bar.high_rao is None or bar.volume_rao is None for bar in prior):
            return _blocked("missing:close")
        prior_high = max(int(bar.high_rao) for bar in prior)
        ratio = _volume_ratio(prior, int(current.volume_rao))
        factors = (
            SignalFactor("prior_high_rao", Decimal(prior_high), None, None, current.source),
            SignalFactor("volume_ratio", ratio, None, None, current.source),
        )
        failed = _failed(candles, self.lookback)
        if failed and _long_position(context):
            return _decision("SELL", "failed_breakout", factors)
        if failed:
            return _decision("NO_SIGNAL", "exit_without_position", factors)
        if int(current.high_rao) > prior_high and int(current.close_rao) <= prior_high:
            return _decision("NO_SIGNAL", "wick", factors)
        if ratio is None:
            return _blocked("missing:volume")
        if int(current.close_rao) > prior_high and ratio > self.volume_ratio_min and context.net_flow_rao > 0:
            return _decision("BUY", "breakout", factors)
        return _decision("NO_SIGNAL", "inside", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _failed(candles: tuple[CandleBar, ...], lookback: int) -> bool:
    """The previous close cleared the high before it, and the current close is back at or under that high."""
    if len(candles) < lookback + 2:
        return False
    previous = candles[-2]
    window = candles[-(lookback + 2) : -2]
    if previous.close_rao is None or any(bar.high_rao is None for bar in window):
        return False
    level = max(int(bar.high_rao) for bar in window)
    current = candles[-1].close_rao
    return current is not None and int(previous.close_rao) > level and int(current) <= level


def _volume_ratio(prior: tuple[CandleBar, ...], current: int) -> Decimal | None:
    """Current volume divided by the mean of the previous volumes. A zero baseline is unavailable."""
    baseline = sum((Decimal(int(bar.volume_rao)) for bar in prior), Decimal(0)) / Decimal(len(prior))
    if baseline == 0:
        return None
    return Decimal(current) / baseline


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
