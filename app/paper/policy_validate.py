"""Validate new BUY signals after a person opts in. The strategy must already be approved.

Old signals are left alone. execution_enabled stays false. This does not approve a strategy or arm an account.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btps import PaperWorker
from app.database.models.btss import StrategySignal
from app.strategy.validation import approved_version_ids, validate_signal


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
    stored = 0
    for signal in rows:
        validate_signal(session, signal.signal_id, "setup-policy", expiry, now)
        stored += 1
    return stored
