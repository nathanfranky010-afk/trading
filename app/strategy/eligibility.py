"""Eligibility gate. A missing input stays missing and blocks evaluation."""

from __future__ import annotations

from app.strategy.contracts import StrategyContext
from app.strategy.protocol import Strategy


def ineligibility(strategy: Strategy, context: StrategyContext) -> str | None:
    """Return the first blocking reason, or None when evaluation may run."""
    identity = context.identity
    if identity.market_kind != "alpha_amm" or identity.ended_block is not None:
        return "lifecycle_not_tradable"
    if not context.finalized:
        return "not_finalized"
    if not context.fresh:
        return "stale"
    market = context.market
    if (
        market.tao_reserve_rao is None
        or market.tao_reserve_rao <= 0
        or market.alpha_reserve_rao is None
        or market.alpha_reserve_rao <= 0
    ):
        return "reserve"
    lookback = int(getattr(strategy, "lookback", 0))
    if lookback > 0 and (context.history_bars is None or context.history_bars < lookback):
        return "short_history"
    present = {feature.name: feature.value for feature in context.features}
    for name in strategy.required_features():
        if name not in present or present[name] is None:
            return f"missing:{name}"
    if getattr(strategy, "requires_quote", False) and _quote_blocked(context):
        return "quote"
    return None


def _quote_blocked(context: StrategyContext) -> bool:
    if not context.quotes:
        return True
    for quote in context.quotes:
        if quote.quality != "complete" or quote.output_rao is None or quote.price_impact is None:
            return True
        if context.max_price_impact is not None and quote.price_impact > context.max_price_impact:
            return True
    return False
