"""Validate new BUY signals after a person opts in. The strategy must already be approved.

SELL and REDUCE for a lifecycle this account still holds are validated when the
strategy version that opened that position is APPROVED. A revoked opener, including
buy_and_hold, does not validate its exits. execution_enabled stays false.
This does not approve a strategy or arm an account.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btps import PaperAttempt, PaperEntry, PaperOrder, PaperWorker
from app.database.models.btss import SignalHistory, StrategySignal
from app.paper.account import snapshot
from app.strategy.validation import approved_version_ids, strategy_allows, validate_signal

EXIT_ACTIONS = ("SELL", "REDUCE")


def set_auto_validation(
    session: Session,
    account_id: int,
    enabled: bool,
    hours: int | None,
    limit: int | None,
    confirmed_at: datetime,
) -> None:
    """Store the opt-in. Off clears the limits. On requires hours, a limit, and this confirmation time."""
    row = session.get(PaperWorker, account_id)
    if row is None:
        raise ConfigError("not_armed")
    row.execution_enabled = False
    row.auto_validate = bool(enabled)
    if not enabled:
        row.auto_validate_hours = None
        row.auto_validate_limit = None
        row.auto_validate_since = None
    else:
        row.auto_validate_hours = hours
        row.auto_validate_limit = limit
        row.auto_validate_since = confirmed_at
    session.flush()


def apply_new_signal_policy(
    session: Session,
    account_id: int,
    now: datetime,
    *,
    watermark: int | None = None,
    max_lag_blocks: int = 0,
) -> int:
    """Validate up to the stored limit of BUY signals that arrived after the person confirmed.

    The limit counts only versions whose latest review is APPROVED. A revoked or
    never-approved version is not in that set, so its older signals cannot fill
    the batch. Those signals stay UNVALIDATED: no stored status means "held back"
    without closing them, and a later approval can validate them. Nothing here
    sets execution_enabled.
    """
    worker = session.get(PaperWorker, account_id)
    if worker is None or not worker.auto_validate:
        return 0
    if worker.auto_validate_since is None or not worker.auto_validate_hours or not worker.auto_validate_limit:
        return 0
    expiry = now + timedelta(hours=int(worker.auto_validate_hours))
    stored = validate_held_exits(
        session,
        account_id,
        now,
        watermark=watermark,
        max_lag_blocks=max_lag_blocks,
        limit=int(worker.auto_validate_limit),
    )
    rows = session.scalars(
        select(StrategySignal)
        .where(
            StrategySignal.action == "BUY",
            StrategySignal.validation_status == "UNVALIDATED",
            StrategySignal.as_of > worker.auto_validate_since,
            StrategySignal.execution_enabled.is_(False),
            StrategySignal.version_id.in_(approved_version_ids()),
        )
        .order_by(StrategySignal.as_of, StrategySignal.signal_id)
        .limit(int(worker.auto_validate_limit))
    ).all()
    for signal in rows:
        if _validate_once(session, signal.signal_id, expiry, now):
            stored += 1
    return stored


def held_lifecycle_ids(session: Session, account_id: int) -> set[int]:
    """Lifecycles with a positive alpha balance. An empty book holds nothing."""
    view = snapshot(session, account_id)
    return {int(lifecycle_id) for lifecycle_id, amount in view.alpha_rao.items() if amount}


def opening_version_id(session: Session, account_id: int, lifecycle_id: int) -> int | None:
    """The strategy version of the BUY that opened the position still on the books.

    A later buy after the alpha balance returned to zero is a new position.
    The earliest buy of a position that already closed is not used.
    """
    opener = _current_open_ref(session, account_id, lifecycle_id)
    if opener is None:
        return None
    signal_id = session.scalar(
        select(PaperOrder.signal_id).where(
            PaperOrder.account_id == account_id,
            PaperOrder.action == "BUY",
            PaperOrder.status == "filled",
            (PaperOrder.decision_id == opener) | (PaperOrder.order_key == opener),
        )
    )
    if signal_id is None:
        return None
    signal = session.get(StrategySignal, signal_id)
    if signal is None or signal.action != "BUY" or int(signal.lifecycle_id) != int(lifecycle_id):
        return None
    return int(signal.version_id)


def _current_open_ref(session: Session, account_id: int, lifecycle_id: int) -> str | None:
    """Journal ref of the buy that opened the alpha still held. None when the balance is zero."""
    rows = session.scalars(
        select(PaperEntry)
        .where(
            PaperEntry.account_id == account_id,
            PaperEntry.lifecycle_id == lifecycle_id,
            PaperEntry.kind.in_(("buy", "sell")),
        )
        .order_by(PaperEntry.id)
    ).all()
    balance = 0
    opener: str | None = None
    for row in rows:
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
    if balance <= 0:
        return None
    return opener


def reversion_stop_from_other_version(session: Session, account_id: int, signal: StrategySignal) -> bool:
    """True when this reversion stop was not published by the version that opened the position.

    v1202's stop is a candidate on a position v1202 opened. On a position opened
    by v27 or by momentum it is not, even when v1202 is the same strategy as v27.
    """
    if signal.action not in EXIT_ACTIONS or "reversion_stop" not in (signal.reasons or []):
        return False
    opener = opening_version_id(session, account_id, int(signal.lifecycle_id))
    if opener is None:
        return False
    return int(signal.version_id) != int(opener)


def without_foreign_stops(
    session: Session, account_id: int, signals: list[StrategySignal]
) -> list[StrategySignal]:
    """Exit candidates with another version's reversion stop removed.

    The newest remaining signal is the one that can validate or anchor a skip.
    That stop has to be dropped before the choice. Otherwise it supersedes the
    opener's sell, the fill rejects it, and the position never exits.
    """
    return [signal for signal in signals if not reversion_stop_from_other_version(session, account_id, signal)]


def exit_opened_by_approved(session: Session, account_id: int, lifecycle_id: int) -> bool:
    """True when this account holds the lifecycle and the opening version is still APPROVED."""
    if lifecycle_id not in held_lifecycle_ids(session, account_id):
        return False
    version_id = opening_version_id(session, account_id, lifecycle_id)
    return version_id is not None and strategy_allows(session, int(version_id)) is None


def validate_held_exits(
    session: Session,
    account_id: int,
    now: datetime,
    *,
    watermark: int | None,
    max_lag_blocks: int,
    limit: int,
) -> int:
    """Validate the newest in-window exit for each held lifecycle. Older ones are superseded.

    A reversion stop from a version that did not open the position is removed
    before that choice, so it cannot supersede the opener's sell.
    The signal must be after auto_validate_since and inside the recheck window.
    One lifecycle contributes at most one validation per pass. The approval is the
    version that opened the current position. execution_enabled stays false.
    """
    worker = session.get(PaperWorker, account_id)
    if (
        worker is None
        or not worker.auto_validate
        or worker.auto_validate_since is None
        or not worker.auto_validate_hours
        or watermark is None
        or max_lag_blocks < 0
        or limit <= 0
    ):
        return 0
    approved: dict[int, int] = {}
    for lifecycle_id in held_lifecycle_ids(session, account_id):
        version_id = opening_version_id(session, account_id, lifecycle_id)
        if version_id is not None and strategy_allows(session, int(version_id)) is None:
            approved[lifecycle_id] = int(version_id)
    if not approved:
        return 0
    floor = int(watermark) - int(max_lag_blocks)
    rows = session.scalars(
        select(StrategySignal)
        .where(
            StrategySignal.action.in_(EXIT_ACTIONS),
            StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATED")),
            StrategySignal.execution_enabled.is_(False),
            StrategySignal.lifecycle_id.in_(approved),
            StrategySignal.as_of > worker.auto_validate_since,
            StrategySignal.as_of_block >= floor,
            StrategySignal.as_of_block <= int(watermark),
        )
        .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
    ).all()
    rows = without_foreign_stops(session, account_id, list(rows))
    by_lifecycle: dict[int, list[StrategySignal]] = {}
    for signal in rows:
        by_lifecycle.setdefault(int(signal.lifecycle_id), []).append(signal)
    expiry = now + timedelta(hours=int(worker.auto_validate_hours))
    stored = 0
    for lifecycle_id, group in by_lifecycle.items():
        if stored >= limit:
            break
        newest = group[-1]
        for older in group[:-1]:
            _supersede(session, account_id, older, newest.signal_id, now)
        if newest.validation_status == "VALIDATED":
            continue
        if _validate_once(
            session,
            newest.signal_id,
            expiry,
            now,
            approval_version_id=approved[lifecycle_id],
        ):
            stored += 1
    return stored


def _validate_once(session, signal_id: str, expiry: datetime, now: datetime, approval_version_id: int | None = None) -> bool:
    """Validate one still-open signal. A row another pass already validated is left as it is.

    The row lock is taken before the status check, so a second session waits and then sees VALIDATED.
    """
    current = session.get(StrategySignal, signal_id, with_for_update=True, populate_existing=True)
    if current is None or current.validation_status == "VALIDATED":
        return False
    decision_block = int(current.as_of_block)
    try:
        validate_signal(
            session,
            signal_id,
            "setup-policy",
            expiry,
            now,
            approval_version_id=approval_version_id,
        )
    except ConfigError as exc:
        if exc.args[:1] != ("already_validated",):
            raise
        return False
    from app.realtime.latency import note

    note(decision_block, "actionable")
    return True


def _supersede(session: Session, account_id: int, signal: StrategySignal, newer_id: str, now: datetime) -> None:
    """An older exit does not sell a second chunk. The row is expired and the attempt says superseded."""
    if signal.validation_status != "EXPIRED":
        signal.validation_status = "EXPIRED"
        signal.execution_enabled = False
        session.add(
            SignalHistory(
                signal_id=signal.signal_id,
                state="SUPERSEDED",
                reason=f"superseded by {newer_id}",
                effective_at=now,
            )
        )
    attempt = session.scalar(
        select(PaperAttempt).where(PaperAttempt.account_id == account_id, PaperAttempt.signal_id == signal.signal_id)
    )
    if attempt is None:
        session.add(
            PaperAttempt(
                account_id=account_id,
                signal_id=signal.signal_id,
                block_number=signal.as_of_block,
                reason="superseded",
            )
        )
    elif attempt.reason in {"unvalidated", "min_hold"}:
        attempt.reason = "superseded"
    session.flush()


def approved_exit_lifecycle_ids(session: Session, account_id: int) -> set[int]:
    """Held lifecycles whose opening strategy version is still APPROVED."""
    return {
        lifecycle_id
        for lifecycle_id in held_lifecycle_ids(session, account_id)
        if exit_opened_by_approved(session, account_id, lifecycle_id)
    }
