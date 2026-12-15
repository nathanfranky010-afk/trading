"""Jump a follow-mode paper cursor that is too far behind the newest quoted signal.

The jump stops before the oldest untried validated buy, and before the oldest
untried validated sell or reduce on a lifecycle the account still holds. A buy
that already has an attempt, including position_limit, does not hold the cursor.
Unvalidated buys the jump does pass, inside the lag window, get one attempt row.
Older signals are not marked. --run does not call this. execution_enabled stays false.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, exists, insert, literal, or_, select
from sqlalchemy.orm import Session

from app.database.models.btas import LiquidityEstimate
from app.database.models.btps import PaperAccount, PaperAlert, PaperAttempt, PaperWorker
from app.database.models.btss import StrategyCheckpoint, StrategySignal
from app.strategy.registry import CONSUMER
from app.strategy.validation import approved_version_ids

log = logging.getLogger("btis.workers")


@dataclass(frozen=True)
class FollowSkip:
    from_block: int | None
    to_block: int
    to_signal_id: str
    skipped: int
    reason: str


def plan_follow_skip(
    *,
    cursor_block: int | None,
    cursor_signal: str | None,
    head_block: int | None,
    head_signal: str | None,
    skipped: int,
    max_lag_blocks: int,
    skip_ahead: bool,
    follow: bool,
    anchor_block: int | None = None,
    anchor_signal: str | None = None,
) -> FollowSkip | None:
    """None when follow should keep walking.

    With no anchor, a jump lands on the newest quoted signal. An anchor is the
    oldest untried validated buy, or the oldest untried validated sell or reduce
    on a held lifecycle, whichever is earlier. The jump stops on the bar before
    that signal, so the normal pass still reaches it.
    """
    if not follow or not skip_ahead or head_block is None or not head_signal:
        return None
    if max_lag_blocks < 0:
        return None
    origin = 0 if cursor_block is None else cursor_block
    lag = head_block - origin
    if lag <= max_lag_blocks:
        return None
    if cursor_block is not None and (
        cursor_block > head_block or (cursor_block == head_block and (cursor_signal or "") >= head_signal)
    ):
        return None
    land_block, land_signal = head_block, head_signal
    if anchor_block is not None and anchor_signal and _anchor_is_pending(cursor_block, cursor_signal, anchor_block, anchor_signal):
        proposed = int(anchor_block) - 1
        if cursor_block is not None and proposed <= cursor_block:
            return None
        land_block, land_signal = proposed, ""
    return FollowSkip(cursor_block, land_block, land_signal, skipped, "lag")


def _anchor_is_pending(cursor_block: int | None, cursor_signal: str | None, anchor_block: int, anchor_signal: str) -> bool:
    """True when the normal pass has not reached this buy yet."""
    if cursor_block is None:
        return True
    if anchor_block > cursor_block:
        return True
    return anchor_block == cursor_block and anchor_signal > (cursor_signal or "")


def signal_is_stale(cursor_block: int | None, cursor_signal: str | None, block: int, signal_id: str) -> bool:
    """True when the signal is already behind the cursor. The cursor signal itself is included."""
    if cursor_block is None:
        return False
    if block < cursor_block:
        return True
    if block == cursor_block and signal_id <= (cursor_signal or ""):
        return True
    return False


def realtime_signal_is_stale(session: Session, account_id: int, signal: StrategySignal) -> bool:
    """A live paper account does not fill a signal the cursor has already passed."""
    account = session.get(PaperAccount, account_id)
    worker = session.get(PaperWorker, account_id)
    if account is None or worker is None or account.mode != "REALTIME_PAPER":
        return False
    return signal_is_stale(worker.last_block, worker.last_signal_id, int(signal.as_of_block), signal.signal_id)


def apply_follow_skip(session: Session, worker: PaperWorker, plan: FollowSkip, now: datetime) -> FollowSkip:
    """Move the cursor and append one alert. No order, fill, or attempt is written."""
    worker.last_block = plan.to_block
    worker.last_signal_id = plan.to_signal_id
    worker.updated_at = now
    session.add(
        PaperAlert(
            account_id=worker.account_id,
            code="skip_ahead",
            message=(
                f"from_block={plan.from_block} to_block={plan.to_block} "
                f"skipped={plan.skipped} reason={plan.reason}"
            ),
        )
    )
    return plan


def consider_follow_skip(session: Session, worker: PaperWorker, *, max_lag_blocks: int, skip_ahead: bool, now: datetime) -> FollowSkip | None:
    """Jump when the lag is past the cap, without passing an untried validated order.

    The anchor is the earlier of an untried validated buy and an untried validated
    sell or reduce on a held lifecycle. A cursor that already passed that signal
    moves back to the bar before it. Unvalidated buys left behind inside the
    window get one attempt row.
    """
    if not skip_ahead:
        return None
    watermark = _watermark(session)
    anchor = None
    anchor_reason = "validated_buy"
    if watermark is not None:
        anchor, anchor_reason = _oldest_untried_anchor(session, worker.account_id, watermark, max_lag_blocks)
    applied = _place_cursor(session, worker, anchor, anchor_reason, max_lag_blocks, now)
    if watermark is not None and worker.last_block is not None:
        noted = note_skipped_unvalidated_buys(
            session,
            worker.account_id,
            worker.last_block,
            worker.last_signal_id,
            watermark,
            max_lag_blocks,
        )
        exits = note_skipped_held_exits(
            session,
            worker.account_id,
            worker.last_block,
            worker.last_signal_id,
            watermark,
            max_lag_blocks,
        )
        if noted or exits:
            log.info(
                "paper skip_ahead noted buys=%s exits=%s execution_enabled=false",
                noted,
                exits,
            )
    return applied


def _place_cursor(
    session: Session,
    worker: PaperWorker,
    anchor: tuple[int, str] | None,
    anchor_reason: str,
    max_lag_blocks: int,
    now: datetime,
) -> FollowSkip | None:
    """Land before an untried validated order, or on the newest quoted signal."""
    if anchor is not None and signal_is_stale(worker.last_block, worker.last_signal_id, anchor[0], anchor[1]):
        return _move(session, worker, anchor[0] - 1, "", now, anchor_reason)
    head = newest_quoted_signal(session)
    if head is None:
        return None
    head_block, head_signal = head
    anchor_block = None if anchor is None else anchor[0]
    anchor_signal = None if anchor is None else anchor[1]
    plan = plan_follow_skip(
        cursor_block=worker.last_block,
        cursor_signal=worker.last_signal_id,
        head_block=head_block,
        head_signal=head_signal,
        skipped=0,
        max_lag_blocks=max_lag_blocks,
        skip_ahead=True,
        follow=True,
        anchor_block=anchor_block,
        anchor_signal=anchor_signal,
    )
    if plan is None:
        return None
    skipped = signals_between(session, worker.last_block, worker.last_signal_id, plan.to_block, plan.to_signal_id)
    reason = anchor_reason if plan.to_signal_id == "" else plan.reason
    return _move(session, worker, plan.to_block, plan.to_signal_id, now, reason, skipped=skipped)


def _move(session: Session, worker: PaperWorker, block: int, signal_id: str, now: datetime, reason: str, skipped: int | None = None) -> FollowSkip:
    count = signals_between(session, worker.last_block, worker.last_signal_id, block, signal_id) if skipped is None else skipped
    plan = FollowSkip(worker.last_block, block, signal_id, count, reason)
    return apply_follow_skip(session, worker, plan, now)


def _watermark(session: Session) -> int | None:
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    if checkpoint is None or checkpoint.watermark_block is None:
        return None
    return int(checkpoint.watermark_block)


def _untried_buy_filters(account_id: int, watermark: int, max_lag_blocks: int) -> list:
    floor = int(watermark) - int(max_lag_blocks)
    attempted = exists().where(
        PaperAttempt.account_id == account_id,
        PaperAttempt.signal_id == StrategySignal.signal_id,
    )
    return [
        StrategySignal.action == "BUY",
        StrategySignal.validation_status == "VALIDATED",
        StrategySignal.execution_enabled.is_(False),
        StrategySignal.version_id.in_(approved_version_ids()),
        StrategySignal.as_of_block >= floor,
        StrategySignal.as_of_block <= int(watermark),
        ~attempted,
    ]


def untried_approved_buys(session: Session, account_id: int, watermark: int, max_lag_blocks: int) -> list[StrategySignal]:
    """Validated, approved BUYs in the lag window this account has not attempted."""
    if max_lag_blocks < 0:
        return []
    return list(
        session.scalars(
            select(StrategySignal)
            .where(*_untried_buy_filters(account_id, watermark, max_lag_blocks))
            .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        ).all()
    )


def _oldest_untried_anchor(
    session: Session, account_id: int, watermark: int, max_lag_blocks: int
) -> tuple[tuple[int, str] | None, str]:
    """The earlier untried validated buy or held exit. The reason names which one."""
    buy = oldest_untried_approved_buy(session, account_id, watermark, max_lag_blocks)
    exit_anchor = oldest_untried_held_exit(session, account_id, watermark, max_lag_blocks)
    if buy is None and exit_anchor is None:
        return None, "validated_buy"
    if buy is None or (exit_anchor is not None and exit_anchor < buy):
        return exit_anchor, "validated_exit"
    return buy, "validated_buy"


def oldest_untried_held_exit(session: Session, account_id: int, watermark: int, max_lag_blocks: int) -> tuple[int, str] | None:
    """Newest open SELL or REDUCE on a held lifecycle that this account has not attempted.

    A reversion stop from a version that did not open the position is removed before that choice.
    Older exits are superseded. The jump stops before this one so it can still fill.
    """
    if max_lag_blocks < 0:
        return None
    from app.paper.policy_validate import EXIT_ACTIONS, held_lifecycle_ids, without_foreign_stops

    held = held_lifecycle_ids(session, account_id)
    if not held:
        return None
    floor = int(watermark) - int(max_lag_blocks)
    attempted = exists().where(
        PaperAttempt.account_id == account_id,
        PaperAttempt.signal_id == StrategySignal.signal_id,
    )
    rows = list(
        session.scalars(
            select(StrategySignal)
            .where(
                StrategySignal.action.in_(EXIT_ACTIONS),
                StrategySignal.lifecycle_id.in_(held),
                StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATION_PENDING", "VALIDATED")),
                StrategySignal.execution_enabled.is_(False),
                StrategySignal.as_of_block >= floor,
                StrategySignal.as_of_block <= int(watermark),
                ~attempted,
            )
            .order_by(StrategySignal.as_of_block.desc(), StrategySignal.signal_id.desc())
        ).all()
    )
    chosen = without_foreign_stops(session, account_id, rows)
    if not chosen:
        return None
    return int(chosen[0].as_of_block), str(chosen[0].signal_id)


def oldest_untried_approved_buy(session: Session, account_id: int, watermark: int, max_lag_blocks: int) -> tuple[int, str] | None:
    """Oldest validated, approved BUY in the lag window that this account has not attempted."""
    if max_lag_blocks < 0:
        return None
    row = session.execute(
        select(StrategySignal.as_of_block, StrategySignal.signal_id)
        .where(*_untried_buy_filters(account_id, watermark, max_lag_blocks))
        .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        .limit(1)
    ).first()
    if row is None:
        return None
    return int(row[0]), str(row[1])


def note_skipped_unvalidated_buys(
    session: Session,
    account_id: int,
    cursor_block: int | None,
    cursor_signal: str | None,
    watermark: int,
    max_lag_blocks: int,
) -> int:
    """One insert for unvalidated BUYs the cursor has passed inside the lag window.

    The recheck pass reads these rows after a later validation. Signals older
    than the window are not written. NO_SIGNAL and other actions are not written.
    """
    if cursor_block is None or max_lag_blocks < 0:
        return 0
    floor = int(watermark) - int(max_lag_blocks)
    attempted = exists().where(
        PaperAttempt.account_id == account_id,
        PaperAttempt.signal_id == StrategySignal.signal_id,
    )
    filters = [
        StrategySignal.action == "BUY",
        StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATION_PENDING")),
        StrategySignal.as_of_block >= floor,
        StrategySignal.as_of_block <= int(watermark),
        ~attempted,
        _passed_by(int(cursor_block), cursor_signal or ""),
    ]
    statement = insert(PaperAttempt).from_select(
        ["account_id", "signal_id", "block_number", "reason"],
        select(
            literal(int(account_id)),
            StrategySignal.signal_id,
            StrategySignal.as_of_block,
            literal("unvalidated"),
        ).where(*filters),
    )
    inserted = session.scalars(statement.returning(PaperAttempt.signal_id)).all()
    session.flush()
    return len(inserted)


def note_skipped_held_exits(
    session: Session,
    account_id: int,
    cursor_block: int | None,
    cursor_signal: str | None,
    watermark: int,
    max_lag_blocks: int,
) -> int:
    """One attempt for each held SELL or REDUCE the cursor passed inside the lag window.

    The recheck pass validates the newest of those and leaves the rest superseded.
    Signals older than the window are not written.
    """
    if cursor_block is None or max_lag_blocks < 0:
        return 0
    from app.paper.policy_validate import EXIT_ACTIONS, held_lifecycle_ids

    held = held_lifecycle_ids(session, account_id)
    if not held:
        return 0
    floor = int(watermark) - int(max_lag_blocks)
    attempted = exists().where(
        PaperAttempt.account_id == account_id,
        PaperAttempt.signal_id == StrategySignal.signal_id,
    )
    filters = [
        StrategySignal.action.in_(EXIT_ACTIONS),
        StrategySignal.lifecycle_id.in_(held),
        StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATION_PENDING", "VALIDATED")),
        StrategySignal.execution_enabled.is_(False),
        StrategySignal.as_of_block >= floor,
        StrategySignal.as_of_block <= int(watermark),
        ~attempted,
        _passed_by(int(cursor_block), cursor_signal or ""),
    ]
    statement = insert(PaperAttempt).from_select(
        ["account_id", "signal_id", "block_number", "reason"],
        select(
            literal(int(account_id)),
            StrategySignal.signal_id,
            StrategySignal.as_of_block,
            literal("unvalidated"),
        ).where(*filters),
    )
    inserted = session.scalars(statement.returning(PaperAttempt.signal_id)).all()
    session.flush()
    return len(inserted)


def _passed_by(landing_block: int, landing_signal: str):
    """Rows the new cursor has already passed."""
    return or_(
        StrategySignal.as_of_block < int(landing_block),
        and_(
            StrategySignal.as_of_block == int(landing_block),
            StrategySignal.signal_id <= landing_signal,
        ),
    )


def newest_quoted_signal(session: Session) -> tuple[int, str] | None:
    """Latest signal whose block has a non-stale quote for that lifecycle."""
    quoted = (
        select(LiquidityEstimate.block_number)
        .where(
            LiquidityEstimate.lifecycle_id == StrategySignal.lifecycle_id,
            LiquidityEstimate.block_number == StrategySignal.as_of_block,
            LiquidityEstimate.stale.is_(False),
        )
        .exists()
    )
    row = session.execute(
        select(StrategySignal.as_of_block, StrategySignal.signal_id)
        .where(quoted)
        .order_by(StrategySignal.as_of_block.desc(), StrategySignal.signal_id.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    return int(row[0]), str(row[1])


def signals_between(
    session: Session,
    cursor_block: int | None,
    cursor_signal: str | None,
    head_block: int,
    head_signal: str,
) -> int:
    """How many signals the jump will pass, including the head signal."""
    filters = [StrategySignal.as_of_block <= head_block]
    if cursor_block is not None:
        filters.append(StrategySignal.as_of_block >= cursor_block)
    rows = session.execute(select(StrategySignal.as_of_block, StrategySignal.signal_id).where(*filters)).all()
    return sum(
        1
        for block, signal_id in rows
        if _in_skip(int(block), str(signal_id), cursor_block, cursor_signal, head_block, head_signal)
    )


def _in_skip(
    block: int,
    signal_id: str,
    cursor_block: int | None,
    cursor_signal: str | None,
    head_block: int,
    head_signal: str,
) -> bool:
    if cursor_block is not None:
        if block < cursor_block:
            return False
        if block == cursor_block and signal_id <= (cursor_signal or ""):
            return False
    if block > head_block:
        return False
    if block == head_block and signal_id > head_signal:
        return False
    return True
