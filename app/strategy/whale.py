"""Whale research rule. Separate addresses stay separate. Failed, duplicate, and transfer events are not accumulation."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import SignalFactor, StrategyContext, StrategyDecision, WhaleTrade

PRICE_WINDOW_BARS = 64


class WhaleStrategy:
    name = "whale"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.reserve_fraction = Decimal("0.01")
        self.repeated = 2
        self.price_window_bars = PRICE_WINDOW_BARS

    def validate_config(self, config: dict[str, object]) -> str:
        fraction = Decimal(str(config.get("reserve_fraction", self.reserve_fraction)))
        repeated = int(config.get("repeated", self.repeated))  # type: ignore[arg-type]
        window = int(config.get("price_window_bars", self.price_window_bars))  # type: ignore[arg-type]
        if fraction <= 0 or fraction > 1 or repeated < 2 or window < 2:
            raise ConfigError("whale fraction must be in (0, 1] and repeated observations must be at least 2")
        self.reserve_fraction = fraction
        self.repeated = repeated
        self.price_window_bars = window
        payload = {"repeated": repeated, "reserve_fraction": format(fraction, "f")}
        if window != PRICE_WINDOW_BARS:
            payload["price_window_bars"] = window
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        opening = context.opening_reserve_rao
        if opening in (None, 0):
            return _blocked("missing:opening_reserve")
        if context.net_flow_rao is None and len(context.closes_rao) < 2:
            return _blocked("missing:confirmation")
        trades = _unique(context.whale_trades)
        wallets = _by_wallet(trades)
        threshold = Decimal(opening) * self.reserve_fraction
        accumulators = [
            wallet
            for wallet, rows in wallets.items()
            if _net(rows) > 0 and _buys(rows) >= self.repeated and _sized(rows, threshold)
        ]
        distributors = [wallet for wallet, rows in wallets.items() if _net(rows) < 0 and _sells(rows) >= self.repeated]
        factors = (
            SignalFactor("unique_wallets", Decimal(len(wallets)), None, None, "coldkey"),
            SignalFactor("accumulator_wallets", Decimal(len(accumulators)), None, None, "coldkey"),
        )
        priced = _priced_closes(context.closes_rao, self.price_window_bars)
        price_up = _price_rose(priced)
        price_down = _price_fell(priced)
        flow_up = context.net_flow_rao is not None and context.net_flow_rao > 0
        flow_down = context.net_flow_rao is not None and context.net_flow_rao < 0
        if accumulators and (flow_up or price_up is True):
            reasons = ("accumulation",) if len(accumulators) > 1 else ("accumulation", "single_wallet")
            return StrategyDecision(action="BUY", reasons=reasons, factors=factors, blocked_reason=None)
        if distributors and (flow_down or price_down is True) and _long_position(context):
            return _decision("SELL", "distribution", factors)
        if distributors and (flow_down or price_down is True):
            return _decision("NO_SIGNAL", "exit_without_position", factors)
        return _decision("NO_SIGNAL", "unconfirmed", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _unique(trades: tuple[WhaleTrade, ...]) -> tuple[WhaleTrade, ...]:
    seen: set[tuple[str, str, int]] = set()
    kept: list[WhaleTrade] = []
    for trade in trades:
        if trade.failed or trade.kind not in {"alpha_buy", "alpha_sell"}:
            continue
        key = (trade.kind, trade.coldkey, trade.event_index)
        if key in seen:
            continue
        seen.add(key)
        kept.append(trade)
    return tuple(kept)


def _by_wallet(trades: tuple[WhaleTrade, ...]) -> dict[str, list[WhaleTrade]]:
    grouped: dict[str, list[WhaleTrade]] = {}
    for trade in trades:
        grouped.setdefault(trade.coldkey, []).append(trade)
    return grouped


def _net(rows: list[WhaleTrade]) -> int:
    buys = sum(row.tao_net_rao or 0 for row in rows if row.kind == "alpha_buy")
    sells = sum(row.tao_gross_rao or 0 for row in rows if row.kind == "alpha_sell")
    return buys - sells


def _buys(rows: list[WhaleTrade]) -> int:
    return sum(1 for row in rows if row.kind == "alpha_buy")


def _sells(rows: list[WhaleTrade]) -> int:
    return sum(1 for row in rows if row.kind == "alpha_sell")


def _sized(rows: list[WhaleTrade], threshold: Decimal) -> bool:
    return any(row.kind == "alpha_buy" and Decimal(row.tao_gross_rao or 0) >= threshold for row in rows)


def _priced_closes(closes: tuple[int | None, ...], bars: int) -> tuple[int | None, ...]:
    """Current close against the close `bars` back. The cache's oldest bar is not the window."""
    if bars < 1 or len(closes) <= bars:
        return closes
    return closes[-bars:]


def _price_rose(closes: tuple[int | None, ...]) -> bool | None:
    if len(closes) < 2 or closes[0] is None or closes[-1] is None:
        return None
    return int(closes[-1]) > int(closes[0])


def _price_fell(closes: tuple[int | None, ...]) -> bool | None:
    if len(closes) < 2 or closes[0] is None or closes[-1] is None:
        return None
    return int(closes[-1]) < int(closes[0])


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
