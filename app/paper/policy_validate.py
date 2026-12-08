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
from app.database.models.btps import PaperOrder, PaperWorker
from app.database.models.btss import StrategySignal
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


def apply_new_signal_policy(session: Session, account_id: int, now: datetime) -> int:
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
    stored = validate_held_exits(session, account_id, now, limit=int(worker.auto_validate_limit))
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
        validate_signal(session, signal.signal_id, "setup-policy", expiry, now)
        stored += 1
    return stored


def held_lifecycle_ids(session: Session, account_id: int) -> set[int]:
    """Lifecycles with a positive alpha balance. An empty book holds nothing."""
    view = snapshot(session, account_id)
    return {int(lifecycle_id) for lifecycle_id, amount in view.alpha_rao.items() if amount}


def opening_version_id(session: Session, account_id: int, lifecycle_id: int) -> int | None:
    """The strategy version of the earliest filled BUY that opened this lifecycle."""
    return session.scalar(
        select(StrategySignal.version_id)
        .join(PaperOrder, PaperOrder.signal_id == StrategySignal.signal_id)
        .where(
            PaperOrder.account_id == account_id,
            PaperOrder.status == "filled",
            PaperOrder.action == "BUY",
            StrategySignal.action == "BUY",
            StrategySignal.lifecycle_id == lifecycle_id,
        )
        .order_by(PaperOrder.id)
        .limit(1)
    )


def exit_opened_by_approved(session: Session, account_id: int, lifecycle_id: int) -> bool:
    """True when this account holds the lifecycle and the opening version is still APPROVED."""
    if lifecycle_id not in held_lifecycle_ids(session, account_id):
        return False
    version_id = opening_version_id(session, account_id, lifecycle_id)
    return version_id is not None and strategy_allows(session, int(version_id)) is None


def validate_held_exits(session: Session, account_id: int, now: datetime, *, limit: int) -> int:
    """Validate UNVALIDATED SELL and REDUCE signals for lifecycles this account holds.

    The approval is the opening version, not the exit signal's own version.
    Signals for a lifecycle that is not held stay UNVALIDATED.
    """
    worker = session.get(PaperWorker, account_id)
    if worker is None or not worker.auto_validate or not worker.auto_validate_hours or limit <= 0:
        return 0
    approved: dict[int, int] = {}
    for lifecycle_id in held_lifecycle_ids(session, account_id):
        version_id = opening_version_id(session, account_id, lifecycle_id)
        if version_id is not None and strategy_allows(session, int(version_id)) is None:
            approved[lifecycle_id] = int(version_id)
    if not approved:
        return 0
    expiry = now + timedelta(hours=int(worker.auto_validate_hours))
    rows = session.scalars(
        select(StrategySignal)
        .where(
            StrategySignal.action.in_(EXIT_ACTIONS),
            StrategySignal.validation_status == "UNVALIDATED",
            StrategySignal.execution_enabled.is_(False),
            StrategySignal.lifecycle_id.in_(approved),
        )
        .order_by(StrategySignal.as_of, StrategySignal.signal_id)
        .limit(int(limit))
    ).all()
    stored = 0
    for signal in rows:
        validate_signal(
            session,
            signal.signal_id,
            "setup-policy",
            expiry,
            now,
            approval_version_id=approved[int(signal.lifecycle_id)],
        )
        stored += 1
    return stored


def approved_exit_lifecycle_ids(session: Session, account_id: int) -> set[int]:
    """Held lifecycles whose opening strategy version is still APPROVED."""
    return {
        lifecycle_id
        for lifecycle_id in held_lifecycle_ids(session, account_id)
        if exit_opened_by_approved(session, account_id, lifecycle_id)
    }
