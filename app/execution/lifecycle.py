"""In-memory dry-run order lifecycle. Events are append-only. Nothing is submitted."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from threading import Lock

from app.core.errors import ConfigError
from app.execution.policy import ExecutionPolicy, ExecutionRequest, evaluate
from app.execution.unsigned import ObservedCall, prepare

TERMINAL = frozenset({"REJECTED", "EXPIRED", "DRY_RUN_COMPLETE", "CANCELLED", "FAILED"})
TRANSITIONS = {
    "CREATED": frozenset({"VALIDATING", "CANCELLED", "EXPIRED"}),
    "VALIDATING": frozenset({"VALIDATED", "REJECTED", "EXPIRED", "CANCELLED", "FAILED"}),
    "VALIDATED": frozenset({"DRY_RUN_COMPLETE", "EXPIRED", "CANCELLED", "FAILED"}),
    "REJECTED": frozenset(),
    "EXPIRED": frozenset(),
    "DRY_RUN_COMPLETE": frozenset(),
    "CANCELLED": frozenset(),
    "FAILED": frozenset(),
}


@dataclass(frozen=True)
class LifecycleEvent:
    sequence: int
    order_key: str | None
    state: str
    reason: str
    at: datetime
    intent_id: str | None = None


@dataclass(frozen=True)
class Order:
    order_key: str
    state: str
    reason: str
    intent_id: str | None
    retry: str
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("execution_disabled")


@dataclass(frozen=True)
class Step:
    order: Order | None
    reason: str
    retry: str
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("execution_disabled")


class Machine:
    """Replayable order log. A halt stays set."""

    def __init__(self) -> None:
        self._events: list[LifecycleEvent] = []
        self._orders: dict[str, Order] = {}
        self._halted = False
        self._lock = Lock()

    @property
    def events(self) -> tuple[LifecycleEvent, ...]:
        with self._lock:
            return tuple(self._events)

    @property
    def halted(self) -> bool:
        with self._lock:
            return self._halted

    def halt(self, at: datetime) -> None:
        with self._lock:
            if self._halted:
                return
            self._events.append(LifecycleEvent(len(self._events) + 1, None, "HALTED", "halted", at, None))
            self._halted = True

    def resume(self) -> None:
        raise ConfigError("halted")

    def cancel(self, order_key: str, at: datetime) -> Step:
        with self._lock:
            order = self._orders.get(order_key)
            if order is None or order.state in TERMINAL:
                raise ConfigError("illegal_transition")
            event = LifecycleEvent(len(self._events) + 1, order_key, "CANCELLED", "cancelled", at, order.intent_id)
            self._events.append(event)
            stored = _order_from(event, "no_retry")
            self._orders[order_key] = stored
            return Step(stored, "cancelled", "no_retry", False)

    def advance(
        self,
        policy: ExecutionPolicy,
        request: ExecutionRequest,
        now: datetime,
        observed: ObservedCall | None = None,
    ) -> Step:
        with self._lock:
            key = _key(request)
            if self._halted:
                return Step(self._orders.get(key), "halted", "halted", False)
            current = self._orders.get(key)
            if current is not None and current.state in TERMINAL:
                return Step(current, current.reason, "no_retry", False)
            if current is not None and current.state != "VALIDATED":
                raise ConfigError("illegal_transition")
            if current is not None:
                return self._finish(current, policy, request, now, observed)
            return self._open(key, policy, request, now, observed)

    @classmethod
    def restore(cls, events: tuple[LifecycleEvent, ...] | list[LifecycleEvent]) -> Machine:
        machine = cls()
        for event in events:
            machine._replay(event)
        return machine

    def _open(
        self,
        key: str,
        policy: ExecutionPolicy,
        request: ExecutionRequest,
        now: datetime,
        observed: ObservedCall | None,
    ) -> Step:
        staged: list[LifecycleEvent] = []
        self._stage(staged, key, "CREATED", "created", now, None)
        self._stage(staged, key, "VALIDATING", "validating", now, None)
        if request.expires_at is None or now >= request.expires_at:
            reason = "missing_expiry" if request.expires_at is None else "stale"
            self._stage(staged, key, "EXPIRED", reason, now, None)
            return self._commit(staged, "no_retry")
        outcome = evaluate(policy, request)
        if outcome.intent is None:
            state = "EXPIRED" if outcome.reason in {"stale", "missing_expiry"} else "REJECTED"
            self._stage(staged, key, state, outcome.reason, now, None)
            return self._commit(staged, "no_retry")
        prepared = prepare(policy, request, observed)
        if prepared.call is None or not prepared.call.complete:
            reason = "missing_call_argument" if prepared.call is not None else prepared.reason
            if reason in {"rejected_secret", "invalid_limit"}:
                self._stage(staged, key, "VALIDATED", "validated", now, outcome.intent.intent_id)
                step = self._commit(staged, "needs_input")
                return Step(step.order, reason, "needs_input", False)
            if prepared.call is None:
                self._stage(staged, key, "REJECTED", prepared.reason, now, None)
                return self._commit(staged, "no_retry")
            self._stage(staged, key, "VALIDATED", "missing_call_argument", now, prepared.call.intent_id)
            return self._commit(staged, "needs_input")
        if prepared.call.intent_id != outcome.intent.intent_id or prepared.call.scale_bytes is not None:
            self._stage(staged, key, "FAILED", "partial_failure", now, outcome.intent.intent_id)
            return self._commit(staged, "no_retry")
        self._stage(staged, key, "VALIDATED", "validated", now, prepared.call.intent_id)
        self._stage(staged, key, "DRY_RUN_COMPLETE", "unsigned", now, prepared.call.intent_id)
        return self._commit(staged, "no_retry")

    def _finish(
        self,
        current: Order,
        policy: ExecutionPolicy,
        request: ExecutionRequest,
        now: datetime,
        observed: ObservedCall | None,
    ) -> Step:
        if request.expires_at is None or now >= request.expires_at:
            reason = "missing_expiry" if request.expires_at is None else "stale"
            event = self._event(current.order_key, "EXPIRED", reason, now, current.intent_id)
            return self._commit([event], "no_retry")
        prepared = prepare(policy, request, observed)
        if prepared.call is None:
            if prepared.reason in {"rejected_secret", "invalid_limit"}:
                return Step(current, prepared.reason, "needs_input", False)
            return Step(current, "duplicate_order", "no_retry", False)
        if current.intent_id is not None and prepared.call.intent_id != current.intent_id:
            return Step(current, "duplicate_order", "no_retry", False)
        if not prepared.call.complete:
            return Step(current, "missing_call_argument", "needs_input", False)
        if prepared.call.scale_bytes is not None:
            event = self._event(current.order_key, "FAILED", "partial_failure", now, current.intent_id)
            return self._commit([event], "no_retry")
        event = self._event(current.order_key, "DRY_RUN_COMPLETE", "unsigned", now, prepared.call.intent_id)
        return self._commit([event], "no_retry")

    def _stage(
        self,
        staged: list[LifecycleEvent],
        order_key: str,
        state: str,
        reason: str,
        at: datetime,
        intent_id: str | None,
    ) -> None:
        previous = staged[-1].state if staged else None
        if previous is None:
            if state != "CREATED":
                raise ConfigError("illegal_transition")
        elif state not in TRANSITIONS[previous]:
            raise ConfigError("illegal_transition")
        staged.append(LifecycleEvent(0, order_key, state, reason, at, intent_id))

    def _event(self, order_key: str, state: str, reason: str, at: datetime, intent_id: str | None) -> LifecycleEvent:
        current = self._orders[order_key]
        if state not in TRANSITIONS[current.state]:
            raise ConfigError("illegal_transition")
        return LifecycleEvent(0, order_key, state, reason, at, intent_id)

    def _commit(self, staged: list[LifecycleEvent], retry: str) -> Step:
        last: Order | None = None
        for item in staged:
            event = LifecycleEvent(len(self._events) + 1, item.order_key, item.state, item.reason, item.at, item.intent_id)
            self._events.append(event)
            assert event.order_key is not None
            last = _order_from(event, "no_retry" if event.state in TERMINAL else retry)
            self._orders[event.order_key] = last
        assert last is not None
        return Step(last, last.reason, last.retry, False)

    def _replay(self, event: LifecycleEvent) -> None:
        if event.sequence != len(self._events) + 1:
            raise ConfigError("illegal_transition")
        if self._halted:
            raise ConfigError("halted")
        if event.state == "HALTED" and event.order_key is None:
            if self._halted:
                raise ConfigError("illegal_transition")
            self._events.append(event)
            self._halted = True
            return
        if event.order_key is None or event.state not in TRANSITIONS and event.state != "CREATED":
            raise ConfigError("illegal_transition")
        current = self._orders.get(event.order_key)
        if current is None:
            if event.state != "CREATED":
                raise ConfigError("illegal_transition")
        elif event.state not in TRANSITIONS[current.state]:
            raise ConfigError("illegal_transition")
        self._events.append(event)
        self._orders[event.order_key] = _order_from(event, "no_retry" if event.state in TERMINAL else "needs_input")


def _key(request: ExecutionRequest) -> str:
    if request.decision_id:
        return request.decision_id
    if request.signal_id:
        return request.signal_id
    return "missing"


def _order_from(event: LifecycleEvent, retry: str) -> Order:
    assert event.order_key is not None
    return Order(event.order_key, event.state, event.reason, event.intent_id, retry, False)
