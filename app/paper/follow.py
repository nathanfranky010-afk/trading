"""Jump a follow-mode paper cursor that is too far behind the newest quoted signal.

Skipped signals are not filled and are not marked traded. --run does not call this.
execution_enabled stays false.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.btas import LiquidityEstimate
from app.database.models.btps import PaperAccount, PaperAlert, PaperWorker
from app.database.models.btss import StrategySignal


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
) -> FollowSkip | None:
    """None when follow should keep walking. A jump lands on the newest quoted signal."""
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
    return FollowSkip(cursor_block, head_block, head_signal, skipped, "lag")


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
    """Query the newest quoted signal and jump when the lag is past the cap."""
    head = newest_quoted_signal(session)
    if head is None:
        return None
    head_block, head_signal = head
    skipped = signals_between(session, worker.last_block, worker.last_signal_id, head_block, head_signal)
    plan = plan_follow_skip(
        cursor_block=worker.last_block,
        cursor_signal=worker.last_signal_id,
        head_block=head_block,
        head_signal=head_signal,
        skipped=skipped,
        max_lag_blocks=max_lag_blocks,
        skip_ahead=skip_ahead,
        follow=True,
    )
    if plan is None:
        return None
    return apply_follow_skip(session, worker, plan, now)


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
