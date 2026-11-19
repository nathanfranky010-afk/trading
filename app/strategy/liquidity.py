"""Liquidity research rule. Impact is the runtime slippage over size. A fee inside the quote is not added again."""

from __future__ import annotations

import json
from decimal import Decimal

from app.analytics.liquidity import price_impact
from app.core.errors import ConfigError
from app.strategy.contracts import QuoteEstimate, SignalFactor, StrategyContext, StrategyDecision


class LiquidityStrategy:
    name = "liquidity"
    version = "0"
    lookback = 0
    requires_quote = True

    def __init__(self) -> None:
        self.sizes_rao: tuple[int, ...] = ()
        self.min_reserve_rao: int | None = None

    def validate_config(self, config: dict[str, object]) -> str:
        raw_sizes = config.get("sizes_rao", [])
        raw_min = config.get("min_reserve_rao")
        if not isinstance(raw_sizes, list) or any(not isinstance(size, int) or size <= 0 for size in raw_sizes):
            raise ConfigError("liquidity sizes must be positive rao integers")
        if not isinstance(raw_min, int) or raw_min <= 0:
            raise ConfigError("liquidity minimum reserve must be a positive rao integer")
        self.sizes_rao = tuple(raw_sizes)
        self.min_reserve_rao = raw_min
        payload = {"min_reserve_rao": raw_min, "sizes_rao": list(self.sizes_rao)}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        if not self.sizes_rao or self.min_reserve_rao is None:
            return _blocked("missing:quote_sizes")
        if context.max_price_impact is None:
            return _blocked("missing:max_impact")
        tao = context.market.tao_reserve_rao
        alpha = context.market.alpha_reserve_rao
        if tao in (None, 0) or alpha in (None, 0):
            return _blocked("reserve")
        if tao < self.min_reserve_rao or alpha < self.min_reserve_rao:
            return _blocked("liquidity")
        if not context.quotes:
            return _blocked("missing:quote")
        factors: list[SignalFactor] = []
        for size in self.sizes_rao:
            buy = _find(context, "tao_to_alpha", size)
            if buy is None or buy.output_rao is None:
                return _blocked("missing:quote")
            sell = _find(context, "alpha_to_tao", buy.output_rao)
            if sell is None or sell.output_rao is None:
                return _blocked("missing:quote")
            if _stale(context, buy) or _stale(context, sell):
                return _blocked("stale")
            for quote in (buy, sell):
                impact = price_impact(quote.slippage_rao, quote.size_rao)
                if impact is None or impact > context.max_price_impact:
                    return _blocked("impact")
            entry = Decimal(buy.size_rao)
            proceeds = Decimal(sell.output_rao)
            factors.append(SignalFactor(f"entry_cost_{size}", entry, None, None, buy.model_version))
            factors.append(SignalFactor(f"net_return_{size}", (proceeds - entry) / entry, None, None, sell.model_version))
        if any(factor.value is not None and factor.value <= 0 for factor in factors if factor.name.startswith("net_return")):
            return _decision("NO_SIGNAL", "not_viable", tuple(factors))
        return _decision("BUY", "scenario", tuple(factors))

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _find(context: StrategyContext, direction: str, size: int) -> QuoteEstimate | None:
    matches = [quote for quote in context.quotes if quote.direction == direction and quote.size_rao == size]
    return matches[-1] if matches else None


def _stale(context: StrategyContext, quote: QuoteEstimate) -> bool:
    if not context.fresh or quote.quality != "complete" or quote.quoted_at is None:
        return True
    return quote.quoted_at > context.as_of


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
