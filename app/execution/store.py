"""Persist a dry-run log. The caller opens the session. This module does not submit."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btes import ExecutionAlert, ExecutionCall, ExecutionCheckpoint, ExecutionEvent, ExecutionOrder
from app.execution.lifecycle import TERMINAL, LifecycleEvent, Machine
from app.execution.policy import POLICY_VERSION, ExecutionRequest
from app.execution.unsigned import UnsignedCall

_ALERTS = frozenset({"REJECTED", "EXPIRED", "FAILED", "HALTED"})


def save(
    session: Session,
    machine: Machine,
    at: datetime,
    requests: Mapping[str, ExecutionRequest] | None = None,
    calls: Mapping[str, UnsignedCall] | None = None,
) -> int:
    """Insert events that are not already stored. A second save of the same log adds nothing."""
    requests = requests or {}
    calls = calls or {}
    stored = set(session.scalars(select(ExecutionEvent.sequence)).all())
    added = 0
    next_sequence = max(stored, default=0) + 1
    for event in machine.events:
        if event.sequence in stored:
            row = session.get(ExecutionEvent, event.sequence)
            if row is None or row.state != event.state or row.order_key != event.order_key or row.reason != event.reason:
                raise ConfigError("illegal_transition")
            continue
        if event.sequence != next_sequence:
            raise ConfigError("illegal_transition")
        next_sequence += 1
        if event.order_key is not None:
            _order(session, event, requests.get(event.order_key))
        session.add(
            ExecutionEvent(
                sequence=event.sequence,
                order_key=event.order_key,
                state=event.state,
                reason=event.reason,
                at=event.at,
                intent_id=event.intent_id,
            )
        )
        if event.intent_id is not None and event.order_key is not None:
            _call(session, event.order_key, calls.get(event.intent_id))
        if event.state in _ALERTS:
            session.add(
                ExecutionAlert(
                    order_key=event.order_key,
                    code=event.reason,
                    message=event.state,
                    created_at=event.at,
                    execution_enabled=False,
                )
            )
        added += 1
    checkpoint = session.get(ExecutionCheckpoint, 1)
    if checkpoint is None:
        checkpoint = ExecutionCheckpoint(id=1, halted=False, last_sequence=None, updated_at=at, execution_enabled=False)
        session.add(checkpoint)
    checkpoint.halted = machine.halted
    checkpoint.execution_enabled = False
    checkpoint.updated_at = at
    if machine.events:
        checkpoint.last_sequence = machine.events[-1].sequence
    session.flush()
    return added


def load(session: Session) -> Machine:
    """Replay stored events. The halt event stays set."""
    rows = session.scalars(select(ExecutionEvent).order_by(ExecutionEvent.sequence)).all()
    events = tuple(
        LifecycleEvent(row.sequence, row.order_key, row.state, row.reason, row.at, row.intent_id) for row in rows
    )
    return Machine.restore(events)


def _order(session: Session, event: LifecycleEvent, request: ExecutionRequest | None) -> None:
    assert event.order_key is not None
    row = session.get(ExecutionOrder, event.order_key)
    if row is None:
        row = ExecutionOrder(
            order_key=event.order_key,
            state=event.state,
            reason=event.reason,
            retry=_retry(event.state),
            intent_id=event.intent_id,
            policy_version=POLICY_VERSION if request is not None else None,
            decision_id=None if request is None else request.decision_id,
            signal_id=None if request is None else request.signal_id,
            spec_version=None if request is None else request.spec_version,
            block_number=None if request is None else request.block_number,
            action=None if request is None else request.action,
            permitted_rao=None if request is None else request.permitted_rao,
            execution_enabled=False,
        )
        session.add(row)
        session.flush()
        return
    row.state = event.state
    row.reason = event.reason
    row.retry = _retry(event.state)
    row.intent_id = event.intent_id
    row.execution_enabled = False
    session.flush()


def _call(session: Session, order_key: str, call: UnsignedCall | None) -> None:
    if call is None or session.get(ExecutionCall, call.intent_id) is not None:
        return
    arguments = dict(call.arguments)
    session.add(
        ExecutionCall(
            intent_id=call.intent_id,
            order_key=order_key,
            pallet=call.pallet,
            call_name=call.call_name,
            call_hash=call.call_hash,
            spec_version=call.spec_version,
            netuid=call.netuid,
            direction=call.direction,
            gross_input_rao=call.gross_input_rao,
            output_rao=call.output_rao,
            slippage_rao=call.slippage_rao,
            fee_rao=call.fee_rao,
            inclusion_fee_rao=call.inclusion_fee_rao,
            limit_price_rao=arguments.get("limit_price"),
            allow_partial=arguments.get("allow_partial") if isinstance(arguments.get("allow_partial"), bool) else None,
            complete=call.complete,
            execution_enabled=False,
        )
    )
    session.flush()


def _retry(state: str) -> str:
    if state in TERMINAL:
        return "no_retry"
    return "needs_input"
