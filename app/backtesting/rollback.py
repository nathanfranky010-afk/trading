"""Record an unavailable rollback. No approval and no strategy status is restored."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import OperationalRollback, ResearchApproval
from app.database.models.btps import PaperAccount
from app.database.models.btss import Strategy

RULE_VERSION = "m17-rollback-v1"


def record_rollback(session: Session, operator: str, recorded_at: datetime) -> OperationalRollback:
    """Store unavailable. There is no approved snapshot to restore."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(OperationalRollback).where(OperationalRollback.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    before = _statuses(session)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    approved = int(
        session.scalar(select(func.count()).select_from(ResearchApproval).where(ResearchApproval.state == "approved")) or 0
    )
    row = OperationalRollback(
        rule_version=RULE_VERSION,
        state="unavailable",
        paper_accounts=accounts,
        approved_reviews=approved,
        restored_approval_id=None,
        restored_status=None,
        evidence=(
            f"paper accounts {accounts}; approved reviews {approved}; "
            "no approved snapshot; nothing restored; promotion stays refused"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _statuses(session) != before:
        raise ConfigError("strategy")
    if any(status == "VALIDATED" for _, status in before):
        raise ConfigError("strategy")
    return row


def _statuses(session: Session) -> tuple[tuple[str, str], ...]:
    rows = session.scalars(select(Strategy).order_by(Strategy.id)).all()
    return tuple((row.id, row.status) for row in rows)
