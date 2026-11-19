"""Baselines BTBS can call. They are not a portfolio account and not a profit claim."""

from __future__ import annotations

import json

from app.core.errors import ConfigError
from app.strategy.contracts import StrategyContext, StrategyDecision


class HoldTao:
    name = "hold_tao"
    version = "0"
    lookback = 0
    requires_quote = False

    def validate_config(self, config: dict[str, object]) -> str:
        if config:
            raise ConfigError("hold TAO accepts no parameters")
        return json.dumps({"baseline": "hold_tao"}, sort_keys=True)

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        del context
        return StrategyDecision(action="HOLD", reasons=("hold_tao",), factors=(), blocked_reason=None)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


class BuyAndHold:
    name = "buy_and_hold"
    version = "0"
    lookback = 0
    requires_quote = False

    def validate_config(self, config: dict[str, object]) -> str:
        if config:
            raise ConfigError("buy and hold accepts no parameters")
        return json.dumps({"baseline": "buy_and_hold"}, sort_keys=True)

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        identity = context.identity
        if identity.market_kind != "alpha_amm" or identity.ended_block is not None:
            return StrategyDecision(action="BLOCKED", reasons=("lifecycle_not_tradable",), factors=(), blocked_reason="lifecycle_not_tradable")
        holdings = context.portfolio.alpha_rao_by_lifecycle
        if context.portfolio.observed and holdings is not None and holdings.get(identity.lifecycle_id, 0) > 0:
            return StrategyDecision(action="HOLD", reasons=("already_long",), factors=(), blocked_reason=None)
        return StrategyDecision(action="BUY", reasons=("buy_and_hold",), factors=(), blocked_reason=None)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons
