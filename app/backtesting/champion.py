"""Record a champion comparison. With no champion, nothing is posted and no strategy changes."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import ChampionComparison, MonitoringLifecycle, ResearchApproval
from app.database.models.btps import PaperAccount
from app.database.models.btss import Strategy

RULE_VERSION = "m17-compare-v1"


def record_comparison(session: Session, operator: str, compared_at: datetime) -> ChampionComparison:
    """Store not_compared. A higher historical return is not a recommendation."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ChampionComparison).where(ChampionComparison.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    before = _statuses(session)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    approved = int(
        session.scalar(select(func.count()).select_from(ResearchApproval).where(ResearchApproval.state == "approved")) or 0
    )
    active = int(
        session.scalar(
            select(func.count()).select_from(MonitoringLifecycle).where(MonitoringLifecycle.state == "PAPER_ACTIVE")
        )
        or 0
    )
    row = ChampionComparison(
        rule_version=RULE_VERSION,
        state="not_compared",
        paper_accounts=accounts,
        approved_reviews=approved,
        paper_active=active,
        posted_rao=None,
        recommendation=None,
        evidence=(
            f"paper accounts {accounts}; approved reviews {approved}; paper active {active}; "
            "champion absent; capital not posted; a higher historical return is not a recommendation"
        ),
        operator=operator.strip(),
        compared_at=compared_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _statuses(session) != before:
        raise ConfigError("strategy")
    return row


def _statuses(session: Session) -> tuple[tuple[str, str], ...]:
    rows = session.scalars(select(Strategy).order_by(Strategy.id)).all()
    return tuple((row.id, row.status) for row in rows)
