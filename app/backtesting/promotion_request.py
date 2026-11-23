"""Record a refused promotion. This does not call promote or open an account."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.lifecycle import reactivate
from app.core.errors import ConfigError
from app.database.models.btbs import PromotionRequest, ResearchApproval
from app.database.models.btps import PaperAccount
from app.database.models.btss import Strategy

RULE_VERSION = "m17-promotion-v1"


def request_promotion(session: Session, operator: str, requested_at: datetime) -> PromotionRequest:
    """Store refused. Governance is absent, and reactivation stays refused."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PromotionRequest).where(PromotionRequest.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    before = _statuses(session)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    approved = int(
        session.scalar(select(func.count()).select_from(ResearchApproval).where(ResearchApproval.state == "approved")) or 0
    )
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("promotion")
    absence = "absent" if not present else "present"
    row = PromotionRequest(
        rule_version=RULE_VERSION,
        state="refused",
        governance_present=present,
        paper_accounts=accounts,
        approved_reviews=approved,
        paper_account_id=None,
        evidence=(
            f"btbs.governance_versions is {absence}; approved reviews {approved}; "
            "reactivate raises approval; no account was opened"
        ),
        operator=operator.strip(),
        requested_at=requested_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _statuses(session) != before:
        raise ConfigError("strategy")
    if int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0) != accounts:
        raise ConfigError("account")
    return row


def _statuses(session: Session) -> tuple[tuple[str, str], ...]:
    rows = session.scalars(select(Strategy).order_by(Strategy.id)).all()
    return tuple((row.id, row.status) for row in rows)
