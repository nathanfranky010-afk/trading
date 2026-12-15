"""Regime filter. It consumes supplied labels and does not classify prices."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import RegimeObservation, SignalFactor, StrategyContext, StrategyDecision

_CANONICAL = {
    "bullish": "bullish",
    "bearish": "bearish",
    "range_bound": "range_bound",
    "range-bound": "range_bound",
    "high_volatility": "high_volatility",
    "high-volatility": "high_volatility",
    "low_liquidity": "low_liquidity",
    "low-liquidity": "low_liquidity",
    "unknown": "unknown",
    "uncertain": "unknown",
}
# A conflict on one block keeps the earlier name. Unknown wins over every directional label.
_PRECEDENCE = ("unknown", "low_liquidity", "high_volatility", "bearish", "range_bound", "bullish")
_DEFAULTS = {"mean_reversion": ("range_bound",), "momentum": ("bullish",)}
LABEL_WINDOW_BARS = 64
BLOCKS_PER_BAR = 25


class RegimeFilter:
    name = "regime"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.persist = 2
        self.label_window_bars = LABEL_WINDOW_BARS
        self.allowed = {name: labels for name, labels in _DEFAULTS.items()}

    def validate_config(self, config: dict[str, object]) -> str:
        persist = int(config.get("persist", self.persist))  # type: ignore[arg-type]
        window = int(config.get("label_window_bars", self.label_window_bars))  # type: ignore[arg-type]
        raw = config.get("allowed", {name: list(labels) for name, labels in _DEFAULTS.items()})
        if persist < 2 or window < 1 or not isinstance(raw, dict):
            raise ConfigError("regime persistence must be at least 2 and allowed labels must be a map")
        allowed: dict[str, tuple[str, ...]] = {}
        for name, labels in raw.items():
            if not isinstance(name, str) or not isinstance(labels, list) or not labels:
                raise ConfigError("each regime rule needs a strategy name and at least one label")
            canonical = tuple(_CANONICAL.get(str(label), "unknown") for label in labels)
            if "unknown" in canonical:
                raise ConfigError("unknown is not a confirming regime")
            allowed[name] = canonical
        self.persist = persist
        self.label_window_bars = window
        self.allowed = allowed
        payload = {"allowed": {name: list(labels) for name, labels in sorted(allowed.items())}, "persist": persist}
        if window != LABEL_WINDOW_BARS:
            payload["label_window_bars"] = window
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        label, confidence = _active(context.regime_history, context.as_of_block, self.persist, self.label_window_bars)
        factors = (SignalFactor("confidence", confidence, None, None, "regime"),)
        target = context.target_strategy
        if target not in self.allowed:
            return _decision("NO_SIGNAL", "not_required", factors, label)
        if label == "unknown":
            return _blocked("unknown", factors)
        if label not in self.allowed[target]:
            return _blocked("incompatible", factors, label)
        return _decision("NO_SIGNAL", "compatible", factors, label)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _active(
    history: tuple[RegimeObservation, ...],
    as_of_block: int,
    persist: int,
    window_bars: int = LABEL_WINDOW_BARS,
) -> tuple[str, Decimal | None]:
    floor = as_of_block - window_bars * BLOCKS_PER_BAR
    by_block: dict[int, list[RegimeObservation]] = {}
    for observation in history:
        if observation.block_number < floor:
            continue
        if observation.block_number > as_of_block:
            continue
        by_block.setdefault(observation.block_number, []).append(observation)
    active = "unknown"
    confidence: Decimal | None = None
    pending: str | None = None
    count = 0
    for block in sorted(by_block):
        label, block_confidence = _resolve(by_block[block])
        if label == active:
            pending = None
            count = 0
            confidence = block_confidence
            continue
        if label == pending:
            count += 1
        else:
            pending = label
            count = 1
        if count >= persist:
            active = label
            confidence = block_confidence
            pending = None
            count = 0
    return active, confidence


def _resolve(observations: list[RegimeObservation]) -> tuple[str, Decimal | None]:
    labels = [_CANONICAL.get(observation.label, "unknown") if observation.quality == "complete" else "unknown" for observation in observations]
    winner = min(labels, key=_PRECEDENCE.index)
    confidence = next(
        (
            observation.confidence
            for observation in observations
            if (_CANONICAL.get(observation.label, "unknown") if observation.quality == "complete" else "unknown") == winner
        ),
        None,
    )
    return winner, confidence


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...], label: str) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason, label), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str, factors: tuple[SignalFactor, ...], label: str | None = None) -> StrategyDecision:
    reasons = (reason,) if label is None else (reason, label)
    return StrategyDecision(action="BLOCKED", reasons=reasons, factors=factors, blocked_reason=reason)  # type: ignore[arg-type]
