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

import logging
import os

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models.btps import PaperEntry, PaperFill, PaperOrder
from app.database.models.btss import StrategySignal
from app.database.models import SubnetLifecycle

MIN_HOLD_BLOCKS = 300
REENTRY_COOLDOWN_BLOCKS = 900
log = logging.getLogger("btis.paper.churn")


def min_hold_blocks() -> int:
    """Blocks a new position must be held before a SELL or REDUCE can fill.

    ``BTIS_PAPER_MIN_HOLD_BLOCKS`` overrides the default. A blank value keeps
    the default. A value that is not a non-negative integer logs a warning and
    keeps the default. This is not a config-schema key.
    """
    return _env_blocks("BTIS_PAPER_MIN_HOLD_BLOCKS", MIN_HOLD_BLOCKS)


def reentry_cooldown_blocks() -> int:
    """Blocks after a full exit before the same netuid can be bought again.

    ``BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS`` overrides the default, with the same
    rules as the minimum hold. This is not a config-schema key.
    """
    return _env_blocks("BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS", REENTRY_COOLDOWN_BLOCKS)


def _env_blocks(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        log.warning("%s=%r is not an integer; using %s", name, raw, default)
        return default
    if value < 0:
        log.warning("%s=%s is negative; using %s", name, value, default)
        return default
    return value


def deferred_exit_quotable(signal_block: int, opened_block: int | None, watermark: int, max_lag_blocks: int) -> bool:
    """True when a deferred exit is still inside its quote window.

    The window is anchored at ``max(signal block, opened + minimum hold)``.
    A sell whose own block is still inside the hold is not quoted: the
    watermark cannot make that signal eligible. The quote itself stays at
    the signal block. The fill looks up that block, and the chain read is
    the same historical alpha-to-TAO quote other exits use.
    """
    if opened_block is None or max_lag_blocks < 0:
        return False
    if int(signal_block) < int(opened_block) + min_hold_blocks():
        return False
    anchor = max(int(signal_block), int(opened_block) + min_hold_blocks())
    waited = int(watermark) - anchor
    return 0 <= waited <= int(max_lag_blocks)


def exit_is_forced(signal) -> bool:
    """True when this exit is a stop or another risk-forced close.

    No paper path produces one. Strategy SELL and REDUCE reasons are research
    signals, so they wait out the minimum hold.
    """
    del signal
    return False


def exit_waiting(session: Session, account_id: int, signal, now_block: int | None = None) -> bool:
    """True when this SELL or REDUCE's own block is inside the minimum hold.

    The signal block has to be at least ``MIN_HOLD_BLOCKS`` after the open.
    A later strategies watermark does not make an earlier sell eligible.
    ``now_block`` is ignored. An unknown open block is not held back. A
    forced exit is not held back.
    """
    del now_block
    if getattr(signal, "action", None) not in {"SELL", "REDUCE"}:
        return False
    if exit_is_forced(signal):
        return False
    opened = position_opened_block(session, account_id, int(signal.lifecycle_id))
    if opened is None:
        return False
    return int(signal.as_of_block) < int(opened) + min_hold_blocks()


def buy_on_cooldown(session: Session, account_id: int, signal, now_block: int | None = None) -> bool:
    """True when this BUY's own block is too soon after a full exit.

    A buy at or before the exit block is rejected, including a same-block
    re-entry. Otherwise the signal block must be at least
    ``REENTRY_COOLDOWN_BLOCKS`` after that exit. The strategies watermark
    does not shorten the wait. ``now_block`` is ignored. A position already
    held in the same lifecycle may be scaled into. A different lifecycle that
    reuses the netuid does not cancel this lifecycle's re-entry cooldown.
    """
    del now_block
    if getattr(signal, "action", None) != "BUY":
        return False
    lifecycle_id = int(signal.lifecycle_id)
    if _lifecycle_still_held(session, account_id, lifecycle_id):
        return False
    exited = last_full_exit_block(session, account_id, int(signal.netuid))
    if exited is None:
        return False
    if int(signal.as_of_block) <= int(exited):
        return True
    return int(signal.as_of_block) < int(exited) + reentry_cooldown_blocks()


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


def _lifecycle_still_held(session: Session, account_id: int, lifecycle_id: int) -> bool:
    """True only when this exact lifecycle already has an open paper position.

    A different lifecycle can reuse the same netuid after subnet termination
    and recreation. Treating any held lifecycle on that netuid as the target
    position would bypass the netuid-wide re-entry cooldown for the new
    lifecycle.
    """
    from app.paper.policy_validate import held_lifecycle_ids

    return int(lifecycle_id) in held_lifecycle_ids(session, account_id)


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
