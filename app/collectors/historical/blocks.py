"""Full-block backfill of a historical range through the archive. Read-only chain access.

Each block commits with its job cursor and its `backfill_<job>` checkpoint, so a stop resumes at
the next height. Stored neighbors must agree on parent hashes.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain.market import MarketStateReader
from app.collectors.blocks.catchup import reader_bundle
from app.collectors.blocks.decode import BlockBundle
from app.collectors.blocks.store import attach_pools, checkpoint, stage_block
from app.collectors.historical.jobs import create_job, cursor_height, mark_blocked, schedule_retry
from app.core.errors import ChainUnavailable, ConfigError, QualityError, RuntimeUnsupported
from app.database.models import Block, CollectionJob
from app.database.partitions import ensure_block_span

SOURCE = "archive"
KIND = "blocks"
BATCH = 24

log = logging.getLogger("btis.collectors")


def range_job(session: Session, start: int, end: int) -> CollectionJob:
    """Resume the unfinished job for exactly this range, else queue a new one. The caller commits."""
    if start < 0 or end < start:
        raise ConfigError(f"range {start}..{end} is empty or negative")
    live, _hash = checkpoint(session)
    if live is not None and end > live:
        raise ConfigError(f"range end {end} is above the live checkpoint {live}; the live collector owns those heights")
    job = session.scalars(
        select(CollectionJob)
        .where(
            CollectionJob.source == SOURCE,
            CollectionJob.kind == KIND,
            CollectionJob.start_block == start,
            CollectionJob.end_block == end,
            CollectionJob.status != "completed",
        )
        .order_by(CollectionJob.id)
    ).first()
    return job or create_job(session, source=SOURCE, kind=KIND, start_block=start, end_block=end)


def _check_neighbors(session: Session, bundle: BlockBundle) -> None:
    previous = session.get(Block, bundle.number - 1)
    if previous is not None and bundle.parent_hash != previous.block_hash:
        raise QualityError(f"block {bundle.number} parent {bundle.parent_hash} is not stored block {previous.block_number}")
    following = session.get(Block, bundle.number + 1)
    if following is not None and following.parent_hash and following.parent_hash != bundle.block_hash:
        raise QualityError(f"stored block {following.block_number} does not descend from block {bundle.number}")


def _store(session: Session, job: CollectionJob, bundle: BlockBundle) -> str:
    existing = session.get(Block, bundle.number)
    if existing is not None and existing.block_hash != bundle.block_hash:
        raise QualityError(f"block {bundle.number} is stored with a different hash")
    _check_neighbors(session, bundle)
    outcome = stage_block(session, bundle, source="backfill", stream=f"backfill_{job.id}")
    if outcome == "duplicate":
        attach_pools(session, bundle)
    job.cursor = str(bundle.number + 1)
    job.last_error = None
    return outcome


async def run_range(reader, engine, job_id: int, *, batch: int = BATCH, interval: float = 0, now=None) -> CollectionJob:
    """Advance one job to its end. Returns the job with status completed, paused, or blocked."""
    market = MarketStateReader(reader)
    with Session(engine) as session:
        job = session.get(CollectionJob, job_id)
        if job.status in {"completed", "blocked"}:
            return job
        job.status = "running"
        job.attempt = int(job.attempt or 0) + 1
        session.commit()
        height, end = cursor_height(job), job.end_block
    while height <= end:
        heights = list(range(height, min(height + batch, end + 1)))
        try:
            bundles = await asyncio.gather(*(reader_bundle(reader, h, market) for h in heights))
        except RuntimeUnsupported as exc:
            from app.blockchain.adaptation import maybe_accept_runtime

            try:
                accepted = await maybe_accept_runtime(reader, engine, exc)
            except ChainUnavailable as unavailable:
                return _finish(engine, job_id, retry=unavailable, now=now)
            if accepted:
                continue
            return _finish(engine, job_id, blocked=f"RuntimeUnsupported: {exc}")
        except ChainUnavailable as exc:
            return _finish(engine, job_id, retry=exc, now=now)
        with Session(engine) as session:
            ensure_block_span(session.connection(), heights[0], heights[-1] + 1)
            session.commit()
        for bundle in bundles:
            with Session(engine) as session:
                job = session.get(CollectionJob, job_id)
                try:
                    outcome = _store(session, job, bundle)
                except QualityError as exc:
                    session.rollback()
                    return _finish(engine, job_id, blocked=f"QualityError: {exc}")
                session.commit()
            if bundle.number % 50 == 0 or bundle.number == end:
                log.info(outcome, extra={"stream": f"backfill_{job_id}", "job_id": job_id, "height": bundle.number, "spec_version": bundle.spec_version})
        height = heights[-1] + 1
        if height <= end:
            await pause_between(interval)
    with Session(engine) as session:
        job = session.get(CollectionJob, job_id)
        job.status = "completed"
        session.commit()
        session.refresh(job)
        session.expunge(job)
        return job


async def pause_between(interval: float, sleep=asyncio.sleep) -> None:
    """Wait between blocks so a catch-up does not saturate the disk. Zero does not wait."""
    if interval > 0:
        await sleep(interval)


def _finish(engine, job_id: int, *, blocked: str | None = None, retry: BaseException | None = None, now=None) -> CollectionJob:
    with Session(engine) as session:
        job = session.get(CollectionJob, job_id)
        if blocked is not None:
            mark_blocked(job, blocked[:500])
        else:
            schedule_retry(job, retry, now=now or datetime.now(timezone.utc), jitter=0)
        session.commit()
        session.refresh(job)
        session.expunge(job)
        return job
