"""Capital-flow research rule. Net flow is buy tao_net minus sell tao_gross. The reserve is the opening reserve."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import FlowTrade, FlowWindow, SignalFactor, StrategyContext, StrategyDecision

_TRADE_KINDS = frozenset({"alpha_buy", "alpha_sell"})


class CapitalFlowStrategy:
    name = "capital_flow"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.windows = ("15m", "1h")
        self.min_volume_rao = 1

    def validate_config(self, config: dict[str, object]) -> str:
        raw = config.get("windows", list(self.windows))
        if not isinstance(raw, list) or not raw or any(not isinstance(item, str) or not item for item in raw):
            raise ConfigError("capital-flow windows must be a non-empty list of interval names")
        volume = int(config.get("min_volume_rao", self.min_volume_rao))  # type: ignore[arg-type]
        if volume < 1:
            raise ConfigError("capital-flow volume must be at least 1 rao")
        self.windows = tuple(raw)
        self.min_volume_rao = volume
        payload = {"min_volume_rao": volume, "windows": list(self.windows)}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        found = {window.interval: window for window in context.flow_windows}
        selected: list[FlowWindow] = []
        for name in self.windows:
            window = found.get(name)
            if window is None or window.net_rao is None:
                return _blocked(f"missing:{name}")
            selected.append(window)
        if any(window.opening_reserve_rao in (None, 0) for window in selected):
            return _blocked("missing:opening_reserve")
        if any(window.previous_net_rao is None for window in selected):
            return _blocked("missing:previous_net")
        for window in selected:
            if _trade_net(window.trades) != window.net_rao:
                return _blocked("reconcile")
        factors = tuple(
            SignalFactor(
                f"flow_ratio_{window.interval}",
                Decimal(int(window.net_rao)) / Decimal(int(window.opening_reserve_rao)),
                None,
                None,
                "opening_reserve",
            )
            for window in selected
        )
        if all(window.net_rao == 0 for window in selected) and any((window.reserve_delta_rao or 0) > 0 for window in selected):
            return _decision("NO_SIGNAL", "emissions_only", factors)
        volumes = tuple(_volume(window.trades) for window in selected)
        if all(int(window.net_rao) > 0 and int(window.net_rao) > int(window.previous_net_rao) and volume >= self.min_volume_rao for window, volume in zip(selected, volumes)):
            return _decision("BUY", "flow", factors)
        if all(int(window.net_rao) < 0 for window in selected) and _long_position(context):
            return _decision("SELL", "flow_reversal", factors)
        if all(int(window.net_rao) < int(window.previous_net_rao) for window in selected) and _long_position(context):
            return _decision("SELL", "flow_weakening", factors)
        return _decision("NO_SIGNAL", "unconfirmed", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _trade_net(trades: tuple[FlowTrade, ...]) -> int:
    buys = sum(trade.tao_net_rao or 0 for trade in trades if trade.kind == "alpha_buy")
    sells = sum(trade.tao_gross_rao or 0 for trade in trades if trade.kind == "alpha_sell")
    return buys - sells


def _volume(trades: tuple[FlowTrade, ...]) -> int:
    counted = [trade for trade in trades if trade.kind in _TRADE_KINDS]
    return sum(trade.tao_net_rao or 0 for trade in counted if trade.kind == "alpha_buy") + sum(
        trade.tao_gross_rao or 0 for trade in counted if trade.kind == "alpha_sell"
    )


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
