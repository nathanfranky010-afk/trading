"""Archive header walk. Pool storage that the runtime does not have stays unwritten."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy.orm import Session

from app.blockchain.parse import storage_missing_message
from app.core.errors import ChainUnavailable
from app.database.models import (
    Block,
    CollectionCheckpoint,
    CollectionJob,
    DataQualityIssue,
    DataQualityReport,
)
from app.collectors.historical.jobs import cursor_height, schedule_retry


@dataclass(frozen=True)
class ArchiveObservation:
    number: int
    block_hash: str
    block_time: datetime
    parent_hash: str | None = None
    spec_version: int | None = None
    extrinsic_count: int | None = None
    event_count: int | None = None
    state_error: str | None = None


def observation_from_history(payload: dict) -> ArchiveObservation:
    """Fields saved by the Phase 01 history probe. Missing fields stay absent."""
    stamp = datetime.fromisoformat(payload["timestamp"])
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return ArchiveObservation(
        number=int(payload["block"]),
        block_hash=str(payload["hash_prefix"]),
        block_time=stamp,
        extrinsic_count=None if payload.get("extrinsics") is None else int(payload["extrinsics"]),
        state_error=payload.get("state_error"),
    )


def run_archive(
    session: Session,
    job: CollectionJob,
    read: Callable[[int], ArchiveObservation],
    *,
    limit: int | None = None,
    now: datetime | None = None,
    jitter: float = 0,
) -> CollectionJob:
    """Advance the job cursor one committed height at a time."""
    if job.status == "blocked":
        return job
    job.status = "running"
    job.attempt = int(job.attempt or 0) + 1
    height = cursor_height(job)
    if height is None:
        raise ChainUnavailable(f"job {job.id} has no cursor")
    done = 0
    while True:
        if job.end_block is not None and height > job.end_block:
            job.status = "completed"
            break
        if limit is not None and done >= limit:
            job.status = "paused"
            break
        try:
            observation = read(height)
        except ChainUnavailable as exc:
            schedule_retry(job, exc, now=now or datetime.now(timezone.utc), jitter=jitter)
            break
        _record(session, job, observation)
        done += 1
        height = int(job.cursor)
    session.flush()
    return job


def _record(session: Session, job: CollectionJob, observation: ArchiveObservation) -> None:
    existing = session.get(Block, observation.number)
    if existing is None:
        session.add(
            Block(
                block_number=observation.number,
                block_hash=observation.block_hash,
                parent_hash=observation.parent_hash,
                block_time=observation.block_time,
                spec_version=observation.spec_version,
                extrinsic_count=observation.extrinsic_count,
                event_count=observation.event_count,
                source="backfill",
            )
        )
        session.flush()
    elif existing.block_hash != observation.block_hash:
        raise ChainUnavailable(
            f"block {observation.number} is already stored with a different hash"
        )
    if observation.state_error:
        message = storage_missing_message({"state_error": observation.state_error})
        report = DataQualityReport(
            job_id=job.id,
            stream=f"backfill_{job.id}",
            window_start=str(observation.number),
            window_end=str(observation.number),
            unsupported_count=1,
        )
        session.add(report)
        session.flush()
        session.add(
            DataQualityIssue(
                report_id=report.id,
                block_number=observation.number,
                object_type="subnet_pool_snapshots",
                object_key={"block_number": observation.number},
                issue_code="runtime_unsupported",
                severity="info",
                raw={"state_error": observation.state_error},
                status="quarantined",
                detail=message,
            )
        )
    stream = f"backfill_{job.id}"
    checkpoint = session.get(CollectionCheckpoint, stream)
    if checkpoint is None:
        checkpoint = CollectionCheckpoint(stream=stream)
        session.add(checkpoint)
    checkpoint.last_block = observation.number
    checkpoint.last_hash = observation.block_hash
    checkpoint.spec_version = observation.spec_version
    checkpoint.updated_at = datetime.now(timezone.utc)
    job.cursor = str(observation.number + 1)
    job.last_error = None
