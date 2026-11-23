"""Record an operational review. The review does not change a strategy or send a report."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES, INGESTION
from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint
from app.database.models.btbs import OperationalReview
from app.database.models.btss import Strategy
from app.monitoring.status import evaluate as operational_status

RULE_VERSION = "m17-ops-v1"


def review(session: Session, operator: str, reviewed_at: datetime) -> OperationalReview:
    """Store the analytics lag and the BTAS status. A second call returns the stored row."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(OperationalReview).where(OperationalReview.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    live = session.get(CollectionCheckpoint, INGESTION)
    candles = session.get(CollectionCheckpoint, CANDLES)
    if live is None or live.last_block is None or candles is None or candles.last_block is None:
        raise ConfigError("checkpoint")
    before = _statuses(session)
    row = OperationalReview(
        rule_version=RULE_VERSION,
        btas_status={item.system: item.status for item in operational_status(session, reviewed_at)}["BTAS"],
        lag_blocks=int(live.last_block) - int(candles.last_block),
        live_block=int(live.last_block),
        analytics_block=int(candles.last_block),
        schedule=None,
        recipient=None,
        operator=operator.strip(),
        reviewed_at=reviewed_at,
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
