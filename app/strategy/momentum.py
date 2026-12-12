"""Momentum research rule. Fast and slow EMA use smoothing 2/(length+1), seeded by the first SMA."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import SignalFactor, StrategyContext, StrategyDecision

_DEFAULTS = {"ema_fast": 12, "ema_slow": 26, "return_bars": 24, "volume_ratio_min": "1.5"}


class MomentumStrategy:
    name = "momentum"
    version = "0"
    requires_quote = False

    def __init__(self) -> None:
        self.ema_fast = 12
        self.ema_slow = 26
        self.return_bars = 24
        self.volume_ratio_min = Decimal("1.5")

    @property
    def lookback(self) -> int:
        return max(self.ema_slow, self.return_bars + 1)

    def validate_config(self, config: dict[str, object]) -> str:
        fast = int(config.get("ema_fast", _DEFAULTS["ema_fast"]))  # type: ignore[arg-type]
        slow = int(config.get("ema_slow", _DEFAULTS["ema_slow"]))  # type: ignore[arg-type]
        bars = int(config.get("return_bars", _DEFAULTS["return_bars"]))  # type: ignore[arg-type]
        ratio = Decimal(str(config.get("volume_ratio_min", _DEFAULTS["volume_ratio_min"])))
        if fast < 1 or slow <= fast or bars < 1 or ratio <= 0:
            raise ConfigError("momentum lengths must be positive and the slow EMA must be longer")
        self.ema_fast = fast
        self.ema_slow = slow
        self.return_bars = bars
        self.volume_ratio_min = ratio
        payload = {"ema_fast": fast, "ema_slow": slow, "return_bars": bars, "volume_ratio_min": format(ratio, "f")}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        return self.evaluate_bars(context.closes_rao, context.volumes_rao, context.net_flow_rao, _long_position(context))

    def evaluate_bars(self, closes: tuple[int | None, ...], volumes: tuple[int | None, ...],
                      net_flow_rao: int | None, long_position: bool) -> StrategyDecision:
        """Evaluate the same rule on sealed bars without inventing a registry or wallet context."""
        if any(value is None for value in closes):
            return _blocked("missing:close")
        if any(value is None for value in volumes):
            return _blocked("missing:volume")
        if net_flow_rao is None:
            return _blocked("missing:net_flow")
        if len(closes) < self.lookback or len(volumes) < self.return_bars + 1:
            return _decision("NO_SIGNAL", "warmup")
        fast = _ema([int(value) for value in closes], self.ema_fast)
        slow = _ema([int(value) for value in closes], self.ema_slow)
        if fast is None or slow is None:
            return _decision("NO_SIGNAL", "warmup")
        change = _return(closes, self.return_bars)
        ratio = _volume_ratio(volumes, self.return_bars)
        factors = (
            SignalFactor("ema_fast", fast, None, None, "closes"),
            SignalFactor("ema_slow", slow, None, None, "closes"),
            SignalFactor("return", change, None, None, "closes"),
            SignalFactor("volume_ratio", ratio, None, None, "volumes"),
            SignalFactor("net_flow_rao", Decimal(net_flow_rao), None, None, "flow"),
        )
        if volumes[-1] == 0:
            return _decision("NO_SIGNAL", "zero_volume", factors)
        if fast == slow:
            return _decision("NO_SIGNAL", "flat", factors)
        if fast < slow:
            if long_position:
                return _decision("SELL", "trend_reverse", factors)
            return _decision("NO_SIGNAL", "exit_without_position", factors)
        if change is None or ratio is None:
            return _blocked("missing:return", factors)
        if change > 0 and ratio > self.volume_ratio_min and net_flow_rao > 0:
            return _decision("BUY", "momentum", factors)
        if net_flow_rao <= 0 and long_position:
            return _decision("SELL", "flow_weak", factors)
        return _decision("NO_SIGNAL", "gates", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _ema(values: list[int], length: int) -> Decimal | None:
    if len(values) < length:
        return None
    alpha = Decimal(2) / Decimal(length + 1)
    current = sum((Decimal(value) for value in values[:length]), Decimal(0)) / Decimal(length)
    for value in values[length:]:
        current = alpha * Decimal(value) + (Decimal(1) - alpha) * current
    return current


def _return(closes: tuple[int | None, ...], bars: int) -> Decimal | None:
    if len(closes) <= bars or closes[-1] is None or closes[-1 - bars] in (None, 0):
        return None
    return Decimal(int(closes[-1])) / Decimal(int(closes[-1 - bars])) - 1


def _volume_ratio(volumes: tuple[int | None, ...], bars: int) -> Decimal | None:
    prior = volumes[-1 - bars : -1]
    if len(prior) < bars or any(value is None for value in prior):
        return None
    baseline = sum((Decimal(int(value)) for value in prior), Decimal(0)) / Decimal(bars)
    if baseline == 0 or volumes[-1] is None:
        return None
    return Decimal(int(volumes[-1])) / baseline


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=factors, blocked_reason=reason)
