"""Human review of one strategy version and one signal. This does not certify a strategy."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btss import SignalHistory, Strategy, StrategyReview, StrategySignal, StrategyVersion

_ORDERS = frozenset({"BUY", "SELL", "REDUCE"})
_OPEN = frozenset({"UNVALIDATED", "VALIDATION_PENDING"})


def approve_strategy(
    session: Session,
    version_id: int,
    reviewer: str,
    evidence: str,
    reviewed_at: datetime,
) -> StrategyReview:
    """Record one human approval. A repeat returns the stored approval. The strategy row stays UNVALIDATED."""
    version = _version(session, version_id, reviewer, evidence)
    current = latest_review(session, version.id)
    if current is not None and current.status == "APPROVED":
        return current
    row = StrategyReview(
        version_id=version.id,
        reviewer=reviewer.strip(),
        status="APPROVED",
        evidence=evidence.strip(),
        execution_enabled=False,
        reviewed_at=reviewed_at,
    )
    session.add(row)
    session.flush()
    return row


def revoke_strategy(
    session: Session,
    version_id: int,
    reviewer: str,
    evidence: str,
    reviewed_at: datetime,
) -> StrategyReview:
    """Revoke an approval. Signals of that version can no longer be validated."""
    if latest_review(session, version_id) is None or latest_review(session, version_id).status != "APPROVED":
        raise ConfigError("not_approved")
    version = _version(session, version_id, reviewer, evidence)
    row = StrategyReview(
        version_id=version.id,
        reviewer=reviewer.strip(),
        status="REVOKED",
        evidence=evidence.strip(),
        execution_enabled=False,
        reviewed_at=reviewed_at,
    )
    session.add(row)
    session.flush()
    return row


def latest_reviews():
    """One row per version. The greatest review id is the latest, matching `latest_review`.

    `max(id)` is the SQLAlchemy 2.0 form of that order. DISTINCT ON is not required.
    """
    latest_id = (
        select(
            StrategyReview.version_id.label("version_id"),
            func.max(StrategyReview.id).label("review_id"),
        )
        .group_by(StrategyReview.version_id)
        .subquery("latest_strategy_review_ids")
    )
    return (
        select(
            StrategyReview.id.label("review_id"),
            StrategyReview.version_id.label("version_id"),
            StrategyReview.status.label("status"),
        )
        .join(latest_id, StrategyReview.id == latest_id.c.review_id)
        .subquery("latest_strategy_reviews")
    )


def approved_version_ids():
    """Versions whose latest review is APPROVED. No review and REVOKED stay out."""
    latest = latest_reviews()
    return select(latest.c.version_id).where(latest.c.status == "APPROVED")


def latest_review(session: Session, version_id: int) -> StrategyReview | None:
    latest = latest_reviews()
    review_id = session.scalar(select(latest.c.review_id).where(latest.c.version_id == version_id))
    if review_id is None:
        return None
    return session.get(StrategyReview, review_id)


def strategy_allows(session: Session, version_id: int) -> str | None:
    """None when the latest human review is APPROVED."""
    row = latest_review(session, version_id)
    if row is None or row.status != "APPROVED":
        return "unapproved_strategy"
    return None


def request_review(session: Session, signal_id: str, operator: str, reviewed_at: datetime) -> StrategySignal:
    """Move one raw signal to VALIDATION_PENDING. A repeat returns the same row."""
    signal = _order(session, signal_id, operator)
    if signal.validation_status == "VALIDATION_PENDING":
        return signal
    if signal.validation_status not in {"UNVALIDATED", "REJECTED", "EXPIRED"}:
        raise ConfigError(signal.validation_status.lower())
    signal.validation_status = "VALIDATION_PENDING"
    signal.execution_enabled = False
    _history(session, signal, "CREATED", f"review requested by {operator.strip()}", reviewed_at)
    return signal


def reject_signal(session: Session, signal_id: str, operator: str, reviewed_at: datetime) -> StrategySignal:
    """Refuse one signal that is waiting for review."""
    signal = _order(session, signal_id, operator)
    if signal.validation_status == "REJECTED":
        return signal
    if signal.validation_status != "VALIDATION_PENDING":
        raise ConfigError("not_pending")
    signal.validation_status = "REJECTED"
    signal.execution_enabled = False
    _history(session, signal, "INVALIDATED", f"rejected by {operator.strip()}", reviewed_at)
    return signal


def revoke_signal(session: Session, signal_id: str, operator: str, reviewed_at: datetime) -> StrategySignal:
    """Withdraw one validated signal. It cannot be filled afterward."""
    signal = _order(session, signal_id, operator)
    if signal.validation_status == "REVOKED":
        return signal
    if signal.validation_status != "VALIDATED":
        raise ConfigError("not_validated")
    signal.validation_status = "REVOKED"
    signal.execution_enabled = False
    _history(session, signal, "INVALIDATED", f"revoked by {operator.strip()}", reviewed_at)
    return signal


def expire_signal(session: Session, signal_id: str, operator: str, reviewed_at: datetime) -> StrategySignal:
    """Mark a validated signal expired once its stored expiry has passed."""
    signal = _order(session, signal_id, operator)
    if signal.validation_status == "EXPIRED":
        return signal
    if signal.validation_status != "VALIDATED" or signal.expires_at is None or reviewed_at < signal.expires_at:
        raise ConfigError("not_expired")
    signal.validation_status = "EXPIRED"
    signal.execution_enabled = False
    _history(session, signal, "EXPIRED", f"expired by {operator.strip()}", reviewed_at)
    return signal


def validate_signal(
    session: Session,
    signal_id: str,
    operator: str,
    expires_at: datetime,
    reviewed_at: datetime,
    *,
    approval_version_id: int | None = None,
) -> StrategySignal:
    """Mark one pending order signal VALIDATED. A repeat with the same expiry is the same row.

    `approval_version_id` is the strategy version whose latest review must be APPROVED.
    Exit signals pass the version that opened the position. A missing value uses the signal's own version.
    """
    signal = _order(session, signal_id, operator)
    if expires_at <= reviewed_at:
        raise ConfigError("expiry")
    approved_id = signal.version_id if approval_version_id is None else approval_version_id
    if strategy_allows(session, approved_id) is not None:
        raise ConfigError("unapproved_strategy")
    if signal.validation_status == "VALIDATED":
        if signal.expires_at != expires_at:
            raise ConfigError("already_validated")
        return signal
    if signal.validation_status not in _OPEN:
        raise ConfigError(signal.validation_status.lower())
    signal.validation_status = "VALIDATED"
    signal.expires_at = expires_at
    signal.execution_enabled = False
    note = f"validated by {operator.strip()}"
    if approval_version_id is not None:
        note = f"{note}; opening version {approval_version_id}"
    _history(session, signal, "ACTIVE", note, reviewed_at)
    return signal


def _version(session: Session, version_id: int, reviewer: str, evidence: str) -> StrategyVersion:
    name = reviewer.strip()
    text = evidence.strip()
    if not name:
        raise ConfigError("reviewer")
    if not text or "://" in text:
        raise ConfigError("evidence")
    version = session.get(StrategyVersion, version_id)
    if version is None:
        raise ConfigError("missing_version")
    strategy = session.get(Strategy, version.strategy_id)
    if strategy is None:
        raise ConfigError("missing_strategy")
    return version


def _order(session: Session, signal_id: str, operator: str) -> StrategySignal:
    if not operator.strip():
        raise ConfigError("operator")
    signal = session.get(StrategySignal, signal_id)
    if signal is None:
        raise ConfigError("missing_signal")
    if signal.action not in _ORDERS:
        raise ConfigError("not_an_order")
    return signal


def _history(session: Session, signal: StrategySignal, state: str, reason: str, effective_at: datetime) -> None:
    session.add(SignalHistory(signal_id=signal.signal_id, state=state, reason=reason, effective_at=effective_at))
    session.flush()
