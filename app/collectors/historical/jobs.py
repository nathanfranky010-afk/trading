"""Resumable collection jobs. The caller commits."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.database.models import CollectionJob

BACKOFF_CAP_SECONDS = 60.0


def create_job(
    session: Session,
    *,
    source: str,
    kind: str,
    start_block: int | None = None,
    end_block: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> CollectionJob:
    job = CollectionJob(
        source=source,
        kind=kind,
        start_block=start_block,
        end_block=end_block,
        start_time=start_time,
        end_time=end_time,
        cursor=None if start_block is None else str(start_block),
        status="queued",
        attempt=0,
    )
    session.add(job)
    session.flush()
    return job


def cursor_height(job: CollectionJob) -> int | None:
    if job.cursor is None:
        return job.start_block
    return int(job.cursor)


def backoff_seconds(attempt: int, jitter: float) -> float:
    """Exponential delay. `jitter` is a fraction in [0, 1)."""
    if attempt < 1:
        raise ValueError("attempt starts at 1")
    if not 0 <= jitter < 1:
        raise ValueError("jitter must be in [0, 1)")
    delay = min(BACKOFF_CAP_SECONDS, float(2 ** (attempt - 1)))
    return delay * (1 + jitter)


def schedule_retry(job: CollectionJob, exc: BaseException, *, now: datetime, jitter: float) -> None:
    job.status = "paused"
    job.last_error = f"{type(exc).__name__}: {exc}"
    job.next_run_at = now + timedelta(seconds=backoff_seconds(max(job.attempt, 1), jitter))


def mark_blocked(job: CollectionJob, reason: str) -> None:
    job.status = "blocked"
    job.last_error = reason
    job.next_run_at = None
