"""Report input quality at a dataset checkpoint. A stale checkpoint is not a regime change."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import _short
from app.config.settings import RegimeSettings
from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint
from app.database.models.btas import MarketRegime, SubnetCorrelation
from app.database.models.btbs import (
    MonitoringBaseline,
    MonitoringDrift,
    MonitoringEvaluation,
    MonitoringQuality,
    ResearchDataset,
)

RULE_VERSION = "m14-quality-v1"


def observe(session: Session, dataset: ResearchDataset, operator: str, observed_at: datetime) -> MonitoringQuality:
    """Store one reading through the dataset checkpoint. No regime label is invented."""
    if dataset.status != "accepted" or dataset.checkpoint_block is None:
        raise ConfigError("rejected dataset")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(MonitoringQuality).where(
            MonitoringQuality.dataset_id == dataset.id,
            MonitoringQuality.rule_version == RULE_VERSION,
        )
    )
    if existing is not None:
        return existing
    baseline_ids = list(session.scalars(select(MonitoringBaseline.id).where(MonitoringBaseline.dataset_id == dataset.id)))
    drift_count = 0
    if baseline_ids:
        drift_count = int(
            session.scalar(
                select(func.count())
                .select_from(MonitoringDrift)
                .join(MonitoringEvaluation, MonitoringEvaluation.id == MonitoringDrift.evaluation_id)
                .where(MonitoringEvaluation.baseline_id.in_(baseline_ids))
            )
            or 0
        )
    if drift_count == 0:
        raise ConfigError("drift")
    regime = RegimeSettings()
    checkpoint = dataset.checkpoint_block
    analytics = _checkpoint(session, "analytics_candles")
    live = _checkpoint(session, "live_blocks")
    lag = None if analytics is None or live is None or live < analytics else live - analytics
    regime_rows = int(
        session.scalar(select(func.count()).select_from(MarketRegime).where(MarketRegime.as_of_block <= checkpoint))
        or 0
    )
    correlation_rows = int(
        session.scalar(
            select(func.count()).select_from(SubnetCorrelation).where(SubnetCorrelation.as_of_block <= checkpoint)
        )
        or 0
    )
    parts = [_short(session, checkpoint, regime.lookback_buckets, regime.lookback)]
    if regime_rows == 0:
        parts.append("no regime row is stored through the checkpoint")
    if correlation_rows == 0:
        parts.append("no correlation row is stored through the checkpoint")
    if lag is not None and lag > 0:
        parts.append("the analytics checkpoint is behind the stored head")
    row = MonitoringQuality(
        dataset_id=dataset.id,
        rule_version=RULE_VERSION,
        status="data_quality",
        reason="; ".join(parts),
        checkpoint_block=checkpoint,
        analytics_block=analytics,
        live_block=live,
        lag_blocks=lag,
        regime_rows=regime_rows,
        correlation_rows=correlation_rows,
        regime_label=None,
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _checkpoint(session: Session, stream: str) -> int | None:
    block = session.scalar(select(CollectionCheckpoint.last_block).where(CollectionCheckpoint.stream == stream))
    return None if block is None else int(block)
