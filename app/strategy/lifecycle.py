"""Signal lifecycle. History is append-only. The clock is supplied by the caller."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.strategy.contracts import Signal, StrategyContext, StrategyDecision, signal_from

_OPEN = frozenset({"CREATED", "ACTIVE"})
_EXIT_REASONS = frozenset({"trend_reversal", "strategy_invalidation", "time_stop", "target", "adverse_price"})


@dataclass(frozen=True)
class HistoryEntry:
    state: str
    reason: str
    effective_at: datetime


@dataclass(frozen=True)
class TrackedSignal:
    signal: Signal
    strategy: str
    version: str
    lifecycle_id: int
    as_of_block: int
    expires_at: datetime | None
    entry_rao: Decimal | None
    stop_rao: Decimal | None
    target_rao: Decimal | None
    gross_reward_risk: Decimal | None
    net_reward_risk: Decimal | None
    history: tuple[HistoryEntry, ...]

    @property
    def state(self) -> str:
        return self.history[-1].state


@dataclass(frozen=True)
class LifecycleResult:
    tracked: TrackedSignal | None
    blocked_reason: str | None


class SignalBook:
    """In-memory book. A repeated idempotency key returns the original record."""

    def __init__(self) -> None:
        self._records: dict[str, TrackedSignal] = {}
        self.watermark = 0

    def submit(
        self,
        strategy: str,
        version: str,
        context: StrategyContext,
        decision: StrategyDecision,
        *,
        effective_at: datetime,
        expires_at: datetime | None = None,
        entry_rao: Decimal | None = None,
        stop_rao: Decimal | None = None,
        target_rao: Decimal | None = None,
        cost_rao: Decimal | None = None,
    ) -> LifecycleResult:
        adjusted = _exit_intention(context, decision)
        signal = signal_from(strategy, version, context, adjusted)
        current = self._records.get(signal.signal_id)
        if current is not None:
            return LifecycleResult(current, None)
        if context.as_of_block <= self.watermark:
            return LifecycleResult(None, "replay")
        if adjusted.action == "BUY":
            gross = reward_risk(target_rao, entry_rao, stop_rao)
            net = net_reward_risk(target_rao, entry_rao, stop_rao, cost_rao)
            if _risk_required(entry_rao, stop_rao, target_rao) and gross is None:
                return LifecycleResult(None, "risk")
        else:
            gross = reward_risk(target_rao, entry_rao, stop_rao)
            net = net_reward_risk(target_rao, entry_rao, stop_rao, cost_rao)
        self._supersede(strategy, context.identity.lifecycle_id, effective_at)
        tracked = TrackedSignal(
            signal=signal,
            strategy=strategy,
            version=version,
            lifecycle_id=context.identity.lifecycle_id,
            as_of_block=context.as_of_block,
            expires_at=expires_at,
            entry_rao=entry_rao,
            stop_rao=stop_rao,
            target_rao=target_rao,
            gross_reward_risk=gross,
            net_reward_risk=net,
            history=(HistoryEntry("CREATED", "created", effective_at),),
        )
        self._records[signal.signal_id] = tracked
        return LifecycleResult(tracked, None)

    def activate(self, signal_id: str, effective_at: datetime) -> TrackedSignal:
        return self._transition(signal_id, "ACTIVE", "activated", effective_at, frozenset({"CREATED"}))

    def expire(self, clock: datetime) -> tuple[TrackedSignal, ...]:
        changed: list[TrackedSignal] = []
        for tracked in list(self._records.values()):
            if tracked.state not in _OPEN or tracked.expires_at is None or tracked.expires_at > clock:
                continue
            changed.append(self._transition(tracked.signal.signal_id, "EXPIRED", "time_stop", clock, _OPEN))
        return tuple(changed)

    def invalidate(self, signal_id: str, reason: str, effective_at: datetime) -> TrackedSignal:
        if reason not in _EXIT_REASONS:
            raise ValueError("unknown exit reason")
        return self._transition(signal_id, "INVALIDATED", reason, effective_at, _OPEN)

    def apply_exit(self, signal_id: str, price_rao: Decimal, effective_at: datetime) -> TrackedSignal:
        tracked = self._records[signal_id]
        if tracked.target_rao is not None and price_rao >= tracked.target_rao:
            return self.invalidate(signal_id, "target", effective_at)
        if tracked.stop_rao is not None and price_rao <= tracked.stop_rao:
            return self.invalidate(signal_id, "adverse_price", effective_at)
        return tracked

    def advance(self, block: int) -> int:
        if block > self.watermark:
            self.watermark = block
        return self.watermark

    def export_state(self) -> tuple[tuple[TrackedSignal, ...], int]:
        return tuple(self._records.values()), self.watermark

    @classmethod
    def restore(cls, records: tuple[TrackedSignal, ...], watermark: int) -> SignalBook:
        book = cls()
        book._records = {record.signal.signal_id: record for record in records}
        book.watermark = watermark
        return book

    def _supersede(self, strategy: str, lifecycle_id: int, effective_at: datetime) -> None:
        for tracked in list(self._records.values()):
            if tracked.strategy == strategy and tracked.lifecycle_id == lifecycle_id and tracked.state in _OPEN:
                self._transition(tracked.signal.signal_id, "SUPERSEDED", "superseded", effective_at, _OPEN)

    def _transition(self, signal_id: str, state: str, reason: str, effective_at: datetime, allowed: frozenset[str]) -> TrackedSignal:
        tracked = self._records[signal_id]
        if tracked.state not in allowed:
            return tracked
        updated = TrackedSignal(
            signal=tracked.signal,
            strategy=tracked.strategy,
            version=tracked.version,
            lifecycle_id=tracked.lifecycle_id,
            as_of_block=tracked.as_of_block,
            expires_at=tracked.expires_at,
            entry_rao=tracked.entry_rao,
            stop_rao=tracked.stop_rao,
            target_rao=tracked.target_rao,
            gross_reward_risk=tracked.gross_reward_risk,
            net_reward_risk=tracked.net_reward_risk,
            history=tracked.history + (HistoryEntry(state, reason, effective_at),),
        )
        self._records[signal_id] = updated
        return updated


def reward_risk(target: Decimal | None, entry: Decimal | None, stop: Decimal | None) -> Decimal | None:
    """(target - entry) / (entry - stop) only when target > entry > stop."""
    if target is None or entry is None or stop is None or not target > entry > stop:
        return None
    return (target - entry) / (entry - stop)


def net_reward_risk(
    target: Decimal | None,
    entry: Decimal | None,
    stop: Decimal | None,
    cost: Decimal | None,
) -> Decimal | None:
    """The same ratio after one cost subtraction. A missing cost stays NULL."""
    if cost is None or target is None or entry is None or stop is None:
        return None
    return reward_risk(target - cost, entry, stop)


def _risk_required(entry: Decimal | None, stop: Decimal | None, target: Decimal | None) -> bool:
    return any(value is not None for value in (entry, stop, target))


def _exit_intention(context: StrategyContext, decision: StrategyDecision) -> StrategyDecision:
    if decision.action not in {"SELL", "REDUCE"} or _long_position(context):
        return decision
    if "exit_without_position" in decision.reasons:
        return decision
    return StrategyDecision(
        action=decision.action,
        reasons=decision.reasons + ("exit_without_position",),
        factors=decision.factors,
        blocked_reason=decision.blocked_reason,
    )


def _long_position(context: StrategyContext) -> bool:
    holdings = context.portfolio.alpha_rao_by_lifecycle
    if not context.portfolio.observed or holdings is None:
        return False
    return holdings.get(context.identity.lifecycle_id, 0) > 0
