"""Local research alerts. Nothing is delivered outside the database."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import AnalysisAlert


def record_alert(
    session: Session,
    alert_key: str,
    opened_at: datetime,
    as_of_block: int,
    evidence: dict | None,
    cooldown: timedelta | None,
) -> tuple[AnalysisAlert, bool]:
    """Return the stored alert and whether this call inserted it.

    A configured cooldown blocks a second row inside that window. An unset cooldown
    does not invent a duration: it only keeps a second copy from opening while the
    latest row for that key is still open.
    """
    latest = session.scalars(
        select(AnalysisAlert)
        .where(AnalysisAlert.alert_key == alert_key)
        .order_by(AnalysisAlert.opened_at.desc())
    ).first()
    if latest is not None and cooldown is not None and opened_at - latest.opened_at < cooldown:
        return latest, False
    if latest is not None and cooldown is None and latest.closed_at is None:
        return latest, False
    row = AnalysisAlert(
        alert_key=alert_key,
        opened_at=opened_at,
        as_of_block=as_of_block,
        evidence=evidence,
        closed_at=None,
    )
    session.add(row)
    return row, True
