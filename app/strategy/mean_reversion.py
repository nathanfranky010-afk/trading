"""Mean reversion. z uses the sample standard deviation of the previous closes, excluding the current bar."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import SignalFactor, StrategyContext, StrategyDecision

_DEFAULTS = {"lookback": 30, "entry_z": "-2", "exit_z": "-0.25", "invalidate_z": "-3"}
RECOVERY_EXIT = "recovery-only-v0"
INVALIDATION_EXIT = "invalidation-exit-v1"


class MeanReversionStrategy:
    name = "mean_reversion"
    version = "0"
    requires_quote = False

    def __init__(self) -> None:
        self.window = 30
        self.entry_z = Decimal("-2")
        self.exit_z = Decimal("-0.25")
        self.invalidate_z = Decimal("-3")
        self.exit_policy = RECOVERY_EXIT
        self.stop_enabled = True

    @property
    def lookback(self) -> int:
        return self.window + 1

    def validate_config(self, config: dict[str, object]) -> str:
        window = int(config.get("lookback", _DEFAULTS["lookback"]))  # type: ignore[arg-type]
        entry = Decimal(str(config.get("entry_z", _DEFAULTS["entry_z"])))
        exit_z = Decimal(str(config.get("exit_z", _DEFAULTS["exit_z"])))
        invalidate = Decimal(str(config.get("invalidate_z", _DEFAULTS["invalidate_z"])))
        exit_policy = config.get("exit_policy", RECOVERY_EXIT)
        stop_enabled = config.get("stop_enabled", True)
        if exit_policy not in (RECOVERY_EXIT, INVALIDATION_EXIT):
            raise ConfigError("unknown mean-reversion exit_policy")
        if not isinstance(stop_enabled, bool):
            raise ConfigError("stop_enabled must be a boolean")
        if window < 2 or not invalidate < entry < exit_z:
            raise ConfigError("mean-reversion thresholds must satisfy invalidate < entry < exit")
        self.window = window
        self.entry_z = entry
        self.exit_z = exit_z
        self.invalidate_z = invalidate
        self.exit_policy = exit_policy
        self.stop_enabled = stop_enabled
        payload = {
            "entry_z": format(entry, "f"),
            "exit_z": format(exit_z, "f"),
            "invalidate_z": format(invalidate, "f"),
            "lookback": window,
        }
        if exit_policy != RECOVERY_EXIT:
            payload["exit_policy"] = exit_policy
        if not stop_enabled:
            payload["stop_enabled"] = False
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        held = _long_position(context)
        invalidation_exit = self.exit_policy == INVALIDATION_EXIT and held
        stop_exit = self.stop_enabled and held
        entry_gate = None
        if context.regime != "range_bound":
            entry_gate = "regime"
        elif context.net_flow_rao is None:
            entry_gate = "missing:net_flow"
        closes = context.closes_rao
        if any(value is None for value in closes):
            return _blocked("missing:close")
        if len(closes) < self.lookback:
            return _decision("NO_SIGNAL", "warmup")
        prior = [int(value) for value in closes[-(self.window + 1) : -1]]
        score = zscore(prior, int(closes[-1]))
        factors = (SignalFactor("z", score, None, None, "closes"),)
        if score is not None and score <= self.invalidate_z and (invalidation_exit or stop_exit):
            reason = "reversion_invalidated" if invalidation_exit else "reversion_stop"
            return _decision("SELL", reason, factors)
        if entry_gate:
            return _blocked(entry_gate)
        if score is None:
            return _decision("NO_SIGNAL", "zero_variance", factors)
        if score <= self.invalidate_z:
            return _blocked("z_invalidate", factors)
        if score <= self.entry_z:
            if context.net_flow_rao < 0:
                return _decision("NO_SIGNAL", "negative_flow", factors)
            return _decision("BUY", "reversion", factors)
        if score >= self.exit_z and _long_position(context):
            return _decision("SELL", "reversion_exit", factors)
        return _decision("NO_SIGNAL", "inside", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def zscore(prior: list[int], current: int) -> Decimal | None:
    """(P - mean) / sample standard deviation. None when the prior window has no variation."""
    count = len(prior)
    if count < 2:
        return None
    mean = sum((Decimal(value) for value in prior), Decimal(0)) / Decimal(count)
    variance = sum((Decimal(value) - mean) ** 2 for value in prior) / Decimal(count - 1)
    if variance == 0:
        return None
    return (Decimal(current) - mean) / _sqrt(variance)


def _sqrt(value: Decimal) -> Decimal:
    guess = Decimal(int(value.to_integral_value()))
    if guess * guess == value and guess >= 0:
        return guess
    root = value.sqrt() if hasattr(value, "sqrt") else None
    if root is not None:
        return root
    import math

    return Decimal(str(math.sqrt(value)))


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=factors, blocked_reason=reason)
