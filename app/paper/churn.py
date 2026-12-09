"""Keep a paper position from being sold and bought again in the same few minutes.

The open block and the last full-exit block come from the journal. A buy fill's
block is the ``PaperFill`` block when one was stored, otherwise the opening
signal's ``as_of_block``. The same lookup dates a sell that took the alpha to
zero. Nothing here adds a column or a config key. ``execution_enabled`` stays
false.

Paper has no stop-loss and no risk-forced exit. ``stop_distance`` only sizes a
buy. ``drawdown_halt`` refuses a buy. ``emergency_stop`` halts the worker and
does not sell. ``exit_is_forced`` stays false until a real forced exit exists,
and a forced exit is the only signal that skips the minimum hold.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models.btps import PaperEntry, PaperFill, PaperOrder
from app.database.models.btss import StrategySignal
from app.database.models import SubnetLifecycle

MIN_HOLD_BLOCKS = 150
REENTRY_COOLDOWN_BLOCKS = 300


def exit_is_forced(signal) -> bool:
    """True when this exit is a stop or another risk-forced close.

    No paper path produces one. Strategy SELL and REDUCE reasons are research
    signals, so they wait out the minimum hold.
    """
    del signal
    return False


def exit_waiting(session: Session, account_id: int, signal, now_block: int | None) -> bool:
    """True when a SELL or REDUCE is still inside the minimum hold.

    ``now_block`` is the strategies watermark, not the signal block. A signal
    emitted a few blocks after the open stays deferred until the watermark has
    moved ``MIN_HOLD_BLOCKS`` past the open. An unknown open block is not
    deferred. A forced exit is not deferred.
    """
    if getattr(signal, "action", None) not in {"SELL", "REDUCE"}:
        return False
    if exit_is_forced(signal):
        return False
    if now_block is None:
        return False
    opened = position_opened_block(session, account_id, int(signal.lifecycle_id))
    if opened is None:
        return False
    return int(now_block) - int(opened) < MIN_HOLD_BLOCKS


def buy_on_cooldown(session: Session, account_id: int, signal, now_block: int | None) -> bool:
    """True when this BUY returns to a netuid that was fully sold too recently.

    A netuid that is still held is not a re-entry. A buy signal dated at or
    before the exit is not a re-entry. The wait is ``REENTRY_COOLDOWN_BLOCKS``
    from that exit to the watermark.
    """
    if getattr(signal, "action", None) != "BUY" or now_block is None:
        return False
    if _netuid_still_held(session, account_id, int(signal.netuid)):
        return False
    exited = last_full_exit_block(session, account_id, int(signal.netuid))
    if exited is None or int(signal.as_of_block) <= int(exited):
        return False
    return int(now_block) - int(exited) < REENTRY_COOLDOWN_BLOCKS


def position_opened_block(session: Session, account_id: int, lifecycle_id: int) -> int | None:
    """Block of the buy that opened the alpha still held. None when the book is flat."""
    balance = 0
    opener: str | None = None
    for row in _legs(session, account_id, lifecycle_id):
        amount = int(row.alpha_rao or 0)
        if row.kind == "buy":
            if balance == 0:
                opener = row.ref
            balance += amount
        else:
            balance -= amount
            if balance <= 0:
                balance = 0
                opener = None
    if balance <= 0 or opener is None:
        return None
    return _ref_block(session, account_id, opener)


def last_full_exit_block(session: Session, account_id: int, netuid: int) -> int | None:
    """Latest block where a sell took one of this netuid's lifecycles to zero alpha."""
    lifecycle_ids = session.scalars(select(SubnetLifecycle.id).where(SubnetLifecycle.netuid == int(netuid))).all()
    latest: int | None = None
    for lifecycle_id in lifecycle_ids:
        for block in _flat_blocks(session, account_id, int(lifecycle_id)):
            if latest is None or block > latest:
                latest = block
    return latest


def _netuid_still_held(session: Session, account_id: int, netuid: int) -> bool:
    from app.paper.policy_validate import held_lifecycle_ids

    held = held_lifecycle_ids(session, account_id)
    if not held:
        return False
    match = session.scalar(
        select(SubnetLifecycle.id).where(
            SubnetLifecycle.id.in_(held),
            SubnetLifecycle.netuid == int(netuid),
        )
    )
    return match is not None


def _flat_blocks(session: Session, account_id: int, lifecycle_id: int) -> list[int]:
    balance = 0
    blocks: list[int] = []
    for row in _legs(session, account_id, lifecycle_id):
        amount = int(row.alpha_rao or 0)
        if row.kind == "buy":
            balance += amount
            continue
        balance -= amount
        if balance <= 0:
            balance = 0
            block = _ref_block(session, account_id, row.ref)
            if block is not None:
                blocks.append(block)
    return blocks


def _legs(session: Session, account_id: int, lifecycle_id: int) -> list[PaperEntry]:
    return list(
        session.scalars(
            select(PaperEntry)
            .where(
                PaperEntry.account_id == account_id,
                PaperEntry.lifecycle_id == lifecycle_id,
                PaperEntry.kind.in_(("buy", "sell")),
            )
            .order_by(PaperEntry.id)
        ).all()
    )


def _ref_block(session: Session, account_id: int, ref: str) -> int | None:
    """Block of the order stored under this journal ref. None when the ref has no order."""
    order = session.scalar(
        select(PaperOrder).where(
            PaperOrder.account_id == account_id,
            or_(PaperOrder.decision_id == ref, PaperOrder.order_key == ref),
        )
    )
    if order is None:
        return None
    fill_block = session.scalar(select(PaperFill.block_number).where(PaperFill.order_id == order.id))
    if fill_block is not None:
        return int(fill_block)
    signal = session.get(StrategySignal, order.signal_id)
    if signal is None:
        return None
    return int(signal.as_of_block)
