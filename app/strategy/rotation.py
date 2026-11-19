"""Rotation research weights. Cash is always one share. A missing ratio is not zero."""

from __future__ import annotations

import json
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import RotationCandidate, SignalFactor, StrategyContext, StrategyDecision


class RotationStrategy:
    name = "rotation"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.top_n = 3
        self.interval = "4h"
        self.min_gap = Decimal(0)

    def validate_config(self, config: dict[str, object]) -> str:
        top_n = int(config.get("top_n", self.top_n))  # type: ignore[arg-type]
        interval = str(config.get("interval", self.interval))
        gap = Decimal(str(config.get("min_gap", self.min_gap)))
        if top_n < 1 or not interval or gap < 0:
            raise ConfigError("rotation needs a positive list size, an interval, and a non-negative gap")
        self.top_n = top_n
        self.interval = interval
        self.min_gap = gap
        payload = {"interval": interval, "min_gap": format(gap, "f"), "top_n": top_n}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        if not context.rotation_candidates:
            return _blocked("missing:universe")
        if context.evaluation_interval != self.interval:
            return _blocked("interval")
        eligible = [row for row in context.rotation_candidates if _eligible(row)]
        if any(not _complete(row) for row in eligible):
            return _blocked("missing:universe")
        open_netuids = [row.netuid for row in eligible]
        if len(open_netuids) != len(set(open_netuids)):
            eligible = [row for row in eligible if open_netuids.count(row.netuid) == 1]
        ranked = sorted((_score(row), row.lifecycle_id, row) for row in eligible if _passes_gates(row))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        chosen = [row for _, _, row in ranked[: self.top_n]]
        held = _held(context)
        if held is not None:
            chosen = _apply_gap(chosen, ranked, held, self.min_gap, self.top_n)
        factors = _weights(chosen)
        selected = {row.lifecycle_id for row in chosen}
        if held is None:
            if not chosen:
                return _decision("NO_SIGNAL", "cash", factors)
            return _decision("BUY", "target_weights", factors)
        entered = selected - held
        exited = held - selected
        factors = factors + (SignalFactor("turnover", Decimal(len(entered) + len(exited)), None, None, "weights"),)
        if entered:
            return _decision("BUY", "rotate", factors)
        if exited and _long_position(context):
            return _decision("SELL", "rotate_out", factors)
        if exited:
            return _decision("NO_SIGNAL", "exit_without_position", factors)
        return _decision("HOLD", "unchanged", factors)

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def _eligible(row: RotationCandidate) -> bool:
    return row.market_kind == "alpha_amm" and row.ended_block is None and not row.reused and not row.inferred


def _complete(row: RotationCandidate) -> bool:
    return None not in (row.relative_strength, row.flow_ratio, row.volume_rao, row.entry_cost_rao, row.exit_cost_rao, row.advantage_rao, row.risk_penalty)


def _passes_gates(row: RotationCandidate) -> bool:
    assert row.volume_rao is not None and row.advantage_rao is not None
    assert row.entry_cost_rao is not None and row.exit_cost_rao is not None
    return row.volume_rao > 0 and row.advantage_rao > row.entry_cost_rao + row.exit_cost_rao


def _score(row: RotationCandidate) -> Decimal:
    assert row.relative_strength is not None and row.flow_ratio is not None and row.risk_penalty is not None
    return row.relative_strength + row.flow_ratio - row.risk_penalty


def _held(context: StrategyContext) -> set[int] | None:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return None
    return {lifecycle_id for lifecycle_id, amount in holdings.items() if amount > 0}


def _apply_gap(
    chosen: list[RotationCandidate],
    ranked: list[tuple[Decimal, int, RotationCandidate]],
    held: set[int],
    gap: Decimal,
    top_n: int,
) -> list[RotationCandidate]:
    """Keep an incumbent unless a challenger clears its score by the configured gap."""
    scores = {row.lifecycle_id: score for score, _, row in ranked}
    incumbents = [row for _, _, row in ranked if row.lifecycle_id in held]
    if not incumbents:
        return chosen
    weakest = min(scores[row.lifecycle_id] for row in incumbents)
    kept = [row for row in chosen if row.lifecycle_id in held or scores[row.lifecycle_id] > weakest + gap]
    if len(kept) < top_n:
        for row in incumbents:
            if row not in kept:
                kept.append(row)
    kept.sort(key=lambda row: (-scores[row.lifecycle_id], row.lifecycle_id))
    return kept[:top_n]


def _weights(chosen: list[RotationCandidate]) -> tuple[SignalFactor, ...]:
    share = Decimal(1) / Decimal(len(chosen) + 1)
    factors = [SignalFactor(f"weight:{row.lifecycle_id}", share, None, None, "weights") for row in chosen]
    factors.append(SignalFactor("weight:cash", Decimal(1) - share * len(chosen), None, None, "weights"))
    return tuple(factors)


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return any(amount > 0 for amount in holdings.values())


def _decision(action: str, reason: str, factors: tuple[SignalFactor, ...] = ()) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(reason,), factors=factors, blocked_reason=None)  # type: ignore[arg-type]


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
