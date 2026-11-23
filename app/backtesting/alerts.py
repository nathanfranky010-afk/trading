"""Open a stored-quality alert. An insufficient drift sample does not open one."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import (
    MonitoringBaseline,
    MonitoringDrift,
    MonitoringEvaluation,
    MonitoringLifecycle,
    MonitoringQuality,
    ResearchDataset,
)
from app.monitoring.incidents import Draft, record

_ACTION = "Read the stored evidence. Nothing was restarted."


def raise_alerts(session: Session, dataset: ResearchDataset, observed_at: datetime) -> int:
    """Record the stale checkpoint once. A drift reading below the sample floor adds no alert."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    quality = session.scalar(select(MonitoringQuality).where(MonitoringQuality.dataset_id == dataset.id))
    if quality is None or quality.execution_enabled:
        raise ConfigError("quality")
    lifecycle = session.scalar(
        select(MonitoringLifecycle.id).where(MonitoringLifecycle.dataset_id == dataset.id).limit(1)
    )
    if lifecycle is None:
        raise ConfigError("lifecycle")
    drifts = list(
        session.scalars(
            select(MonitoringDrift)
            .join(MonitoringEvaluation, MonitoringEvaluation.id == MonitoringDrift.evaluation_id)
            .join(MonitoringBaseline, MonitoringBaseline.id == MonitoringEvaluation.baseline_id)
            .where(MonitoringBaseline.dataset_id == dataset.id)
        )
    )
    if not drifts:
        raise ConfigError("drift")
    drafts: list[Draft] = []
    if quality.lag_blocks is not None and quality.lag_blocks > 0:
        drafts.append(Draft("analytics_checkpoint_behind", "warning", quality.reason, _ACTION))
    return record(session, drafts, observed_at)
