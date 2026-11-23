"""Record stored reliability measurements. The archive job is not restarted."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES, INGESTION
from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint, CollectionJob
from app.database.models.btbs import ReliabilityReading

RULE_VERSION = "m17-reliability-v1"
JOB_ID = 109


def record_reliability(session: Session, operator: str, observed_at: datetime) -> ReliabilityReading:
    """Store the analytics lag and job 109. Recovery time and latency stay unevaluated."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ReliabilityReading).where(ReliabilityReading.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    live = session.get(CollectionCheckpoint, INGESTION)
    candles = session.get(CollectionCheckpoint, CANDLES)
    job = session.get(CollectionJob, JOB_ID)
    if live is None or live.last_block is None or candles is None or candles.last_block is None:
        raise ConfigError("checkpoint")
    if job is None or job.cursor is None or job.status is None:
        raise ConfigError("job")
    cursor = job.cursor
    status = job.status
    lag = int(live.last_block) - int(candles.last_block)
    row = ReliabilityReading(
        rule_version=RULE_VERSION,
        lag_blocks=lag,
        live_block=int(live.last_block),
        analytics_block=int(candles.last_block),
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status=status,
        recovery_time="NOT_EVALUATED",
        latency_evidence="not measured",
        target_ms=None,
        evidence=(
            f"analytics lag {lag}; live {live.last_block}; analytics {candles.last_block}; "
            f"archive job {JOB_ID} cursor {cursor} status {status}; "
            "recovery time NOT_EVALUATED; latency not measured"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if job.cursor != cursor or job.status != status:
        raise ConfigError("job")
    return row
