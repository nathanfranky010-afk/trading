"""Read-only paper acceptance. A missing prerequisite is BLOCKED and no trade is invented."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models.btps import PaperAccount, PaperWorker
from app.database.models.btss import StrategyReview
from app.paper.readiness import survey


def operational_status(session: Session) -> tuple[str, tuple[str, ...]]:
    """BLOCKED while ingestion, warm-up, approval, or an armed account is missing."""
    report = survey(session)
    reasons: list[str] = []
    if report.ingestion_block is None:
        reasons.append("no_ingestion")
    if any(feature.reason == "short_history" for feature in report.features):
        reasons.append("short_history")
    approved = session.scalar(
        select(func.count()).select_from(StrategyReview).where(StrategyReview.status == "APPROVED")
    )
    if not approved:
        reasons.append("no_strategy_approval")
    armed = session.scalar(select(func.count()).select_from(PaperWorker).where(PaperWorker.status == "running"))
    if not armed or session.scalar(select(func.count()).select_from(PaperAccount)) == 0:
        reasons.append("unarmed")
    if reasons:
        return "BLOCKED", tuple(reasons)
    return "READY", ()
