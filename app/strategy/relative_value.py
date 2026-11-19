"""Relative-value research rule. Beta is fit on the training window only. The short leg is not traded."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from app.analytics.correlation import pearson
from app.core.errors import ConfigError
from app.strategy.contracts import PriceLeg, SignalFactor, StrategyContext, StrategyDecision


class RelativeValueStrategy:
    name = "relative_value"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.entry_z = Decimal("-2")
        self.min_correlation = Decimal("0.5")

    def validate_config(self, config: dict[str, object]) -> str:
        entry = Decimal(str(config.get("entry_z", self.entry_z)))
        minimum = Decimal(str(config.get("min_correlation", self.min_correlation)))
        if entry >= 0 or minimum <= 0 or minimum > 1:
            raise ConfigError("relative-value entry z must be negative and correlation must be in (0, 1]")
        self.entry_z = entry
        self.min_correlation = minimum
        payload = {"entry_z": format(entry, "f"), "min_correlation": format(minimum, "f")}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        train_a = context.training_a
        train_b = context.training_b
        eval_a = context.eval_a
        eval_b = context.eval_b
        if None in (train_a, train_b, eval_a, eval_b):
            return _blocked("missing:leg")
        assert train_a is not None and train_b is not None and eval_a is not None and eval_b is not None
        if not _aligned(train_a, train_b) or not _aligned(eval_a, eval_b):
            return _blocked("alignment")
        if train_a.timestamps[-1] >= eval_a.timestamps[0]:
            return _blocked("leakage")
        train_x = _logs(train_b.prices_rao)
        train_y = _logs(train_a.prices_rao)
        if train_x is None or train_y is None:
            return _blocked("missing:price")
        if _unstable(train_x, train_y):
            return _blocked("unstable_beta")
        coefficient = pearson(list(zip(train_y, train_x)), 2)
        if coefficient is None or abs(coefficient) < self.min_correlation:
            return _blocked("broken")
        beta = _beta(train_x, train_y)
        eval_x = _logs(eval_b.prices_rao)
        eval_y = _logs(eval_a.prices_rao)
        if beta is None or eval_x is None or eval_y is None:
            return _blocked("missing:price")
        residuals = [y - beta * x for x, y in zip(eval_x, eval_y)]
        if len(residuals) < 3:
            return _decision("NO_SIGNAL", "warmup")
        score = _z(residuals[:-1], residuals[-1])
        factors = (
            SignalFactor("beta", beta, None, None, "training"),
            SignalFactor("residual_z", score, None, None, "eval"),
            SignalFactor("weight:short", Decimal(0), None, None, "long_only"),
        )
        if score is None:
            return _decision("NO_SIGNAL", "zero_variance", factors)
        if score <= self.entry_z:
            return _long(context, eval_a.lifecycle_id, eval_b, factors)
        if score >= -self.entry_z:
            return _long(context, eval_b.lifecycle_id, eval_a, factors)
        return _decision("NO_SIGNAL", "inside", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _long(
    context: StrategyContext,
    long_id: int,
    hedge: PriceLeg,
    factors: tuple[SignalFactor, ...],
) -> StrategyDecision:
    if not hedge.short_available:
        return _blocked("short_unavailable")
    entry = context.scenario_entry_cost_rao
    exit_cost = context.scenario_exit_cost_rao
    advantage = context.scenario_advantage_rao
    if None in (entry, exit_cost, advantage):
        return _blocked("missing:cost")
    assert entry is not None and exit_cost is not None and advantage is not None
    if advantage <= entry + exit_cost:
        return _decision("NO_SIGNAL", "cost", factors)
    weights = factors + (
        SignalFactor(f"weight:{long_id}", Decimal("0.5"), None, None, "long_only"),
        SignalFactor("weight:cash", Decimal("0.5"), None, None, "long_only"),
    )
    return StrategyDecision(action="BUY", reasons=("long_only",), factors=weights, blocked_reason=None)


def _aligned(left: PriceLeg, right: PriceLeg) -> bool:
    return len(left.timestamps) > 0 and left.timestamps == right.timestamps and len(left.prices_rao) == len(left.timestamps) and len(right.prices_rao) == len(right.timestamps)


def _logs(prices: tuple[int | None, ...]) -> list[Decimal] | None:
    if any(price is None or price <= 0 for price in prices):
        return None
    return [Decimal(int(price)).ln() for price in prices]


def _beta(x_values: list[Decimal], y_values: list[Decimal]) -> Decimal | None:
    count = Decimal(len(x_values))
    if count < 2:
        return None
    mean_x = sum(x_values, Decimal(0)) / count
    mean_y = sum(y_values, Decimal(0)) / count
    variance = sum((x - mean_x) ** 2 for x in x_values)
    if variance == 0:
        return None
    product = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_values, y_values))
    return product / variance


def _unstable(x_values: list[Decimal], y_values: list[Decimal]) -> bool:
    if len(x_values) < 4:
        return True
    midpoint = len(x_values) // 2
    first = _beta(x_values[:midpoint], y_values[:midpoint])
    second = _beta(x_values[midpoint:], y_values[midpoint:])
    if first is None or second is None or first == 0 or second == 0:
        return True
    return (first > 0) != (second > 0)


def _z(prior: list[Decimal], current: Decimal) -> Decimal | None:
    count = len(prior)
    if count < 2:
        return None
    mean = sum(prior, Decimal(0)) / Decimal(count)
    variance = sum((value - mean) ** 2 for value in prior) / Decimal(count - 1)
    if variance == 0:
        return None
    root = variance.sqrt()
    if root == 0:
        return None
    return (current - mean) / root


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
