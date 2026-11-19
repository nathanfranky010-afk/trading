"""Fusion research score. Inputs are already on a 0–100 scale. The score is not a probability."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import FusionFactor, SignalFactor, StrategyContext, StrategyDecision

_WEIGHTS = {
    "price_momentum": Decimal(20),
    "capital_flow": Decimal(25),
    "whale_behavior": Decimal(20),
    "volume": Decimal(15),
    "technical": Decimal(10),
    "liquidity": Decimal(10),
}
_ORDER = tuple(_WEIGHTS)


class FusionStrategy:
    name = "fusion"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.optional: tuple[str, ...] = ()

    def validate_config(self, config: dict[str, object]) -> str:
        raw = config.get("optional", [])
        if not isinstance(raw, list) or any(name not in _WEIGHTS for name in raw):
            raise ConfigError("optional fusion factors must be names from the research weight map")
        self.optional = tuple(raw)
        payload = {"optional": list(self.optional)}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        names = [factor.name for factor in context.fusion_factors]
        if len(names) != len(set(names)):
            return _blocked("duplicate")
        if context.liquidity_failed:
            return _blocked("veto")
        supplied = {factor.name: factor.value for factor in context.fusion_factors}
        for name in _ORDER:
            if name in self.optional:
                continue
            if supplied.get(name) is None:
                return _blocked(f"missing:{name}")
        used = [(name, supplied[name]) for name in _ORDER if supplied.get(name) is not None]
        if not used:
            return _blocked("missing:factor")
        for _, value in used:
            if value < 0 or value > 100:
                return _blocked("scale")
        weight_sum = sum((_WEIGHTS[name] for name, _ in used), Decimal(0))
        score = sum((_WEIGHTS[name] * value for name, value in used), Decimal(0)) / weight_sum
        coverage = weight_sum / sum(_WEIGHTS.values(), Decimal(0))
        factors = (
            SignalFactor("score", score, None, None, "fusion"),
            SignalFactor("coverage", coverage, None, None, "fusion"),
        )
        band = _band(score)
        if band in {"sell", "strong_sell"} and not _long_position(context):
            return _decision("NO_SIGNAL", "exit_without_position", factors, band)
        action = {"strong_buy": "BUY", "buy": "BUY", "hold": "HOLD", "sell": "SELL", "strong_sell": "SELL"}[band]
        return _decision(action, band, factors, band)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def rank(scored: tuple[tuple[int, Decimal], ...]) -> tuple[int, ...]:
    """Higher score first. An equal score keeps the lower lifecycle id."""
    ordered = sorted(scored, key=lambda item: (-item[1], item[0]))
    return tuple(lifecycle_id for lifecycle_id, _ in ordered)


def _band(score: Decimal) -> str:
    if score >= 80:
        return "strong_buy"
    if score >= 65:
        return "buy"
    if score >= 40:
        return "hold"
    if score >= 20:
        return "sell"
    return "strong_sell"


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...], band: str) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason, band), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
