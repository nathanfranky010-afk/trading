"""Strategy boundary. evaluate receives a context and returns a decision."""

from __future__ import annotations

from typing import Protocol

from app.core.errors import ConfigError
from app.strategy.contracts import StrategyContext, StrategyDecision


class Strategy(Protocol):
    name: str
    version: str

    def validate_config(self, config: dict[str, object]) -> str:
        """Return the config hash, or raise ConfigError before evaluation."""

    def required_features(self) -> tuple[str, ...]:
        """Feature names this strategy reads. An empty tuple claims no features."""

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        """Pure decision. No network call, clock read, or database write."""

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        """Reasons already on the decision. This does not recompute them."""


class UnconfiguredStrategy:
    """No trading rule is configured. The decision is BLOCKED."""

    name = "unconfigured"
    version = "0"

    def validate_config(self, config: dict[str, object]) -> str:
        if config:
            raise ConfigError("unconfigured strategy accepts no parameters")
        return "config-empty"

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        del context
        return StrategyDecision(
            action="BLOCKED",
            reasons=("no_rule_configured",),
            factors=(),
            blocked_reason="no_rule_configured",
        )

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons
