"""Full-block backfill of a historical range through the archive. Read-only chain access.

Each block commits with its job cursor and its `backfill_<job>` checkpoint, so a stop resumes at
the next height. Stored neighbors must agree on parent hashes.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain.market import MarketStateReader
from app.collectors.blocks.catchup import (
    _note_limit,
    _set_gather,
    gather_batch,
    provider_limited,
    reader_bundle,
    reset_gather_batch,
)
from app.collectors.blocks.decode import BlockBundle, PoolView, json_safe
from app.collectors.blocks.store import _set_checkpoint, _stage_pool, attach_pools, checkpoint, stage_block
from app.collectors.historical.jobs import create_job, cursor_height, mark_blocked, schedule_retry
from app.core.errors import ChainUnavailable, ConfigError, ParseError, QualityError, RuntimeUnsupported
from app.database.models import Block, CollectionJob, SubnetLifecycle, SubnetPoolSnapshot
from app.database.partitions import ensure_block_span

SOURCE = "archive"
KIND = "blocks"
POOL_KIND = "pools"
BATCH = 24
POOL_CONCURRENCY = 16
POOL_CONCURRENCY_CAP = 32
POOL_COMMIT_EVERY = 100
POOL_LOG_EVERY = 500
POOL_RETRIES = 3
_TRANSIENT = (ChainUnavailable, TimeoutError, ConnectionError, OSError)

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


@dataclass(frozen=True)
class _Life:
    id: int
    netuid: int
    registered_at_block: int
    ended_block: int | None


@dataclass(frozen=True)
class _ReadyPool:
    lifecycle_id: int
    pool: PoolView


@dataclass(frozen=True)
class _ReadyHeight:
    number: int
    block_hash: str
    spec_version: int
    pools: tuple[_ReadyPool, ...]


class _FeeMaps:
    """One `Swap.FeeRate` map per spec version. A failed read is not cached."""

    def __init__(self, reader) -> None:
        self.reader = reader
        self.maps: dict[int, dict[int, int]] = {}
        self.lock = asyncio.Lock()

    async def rates(self, spec_version: int, height: int) -> dict[int, int]:
        cached = self.maps.get(spec_version)
        if cached is not None:
            return cached
        async with self.lock:
            cached = self.maps.get(spec_version)
            if cached is not None:
                return cached
            rows = await self.reader.map("Swap", "FeeRate", height)
            if not isinstance(rows, list):
                raise ParseError("Swap.FeeRate did not return a map")
            parsed: dict[int, int] = {}
            for key, value in rows:
                if value is None:
                    continue
                parsed[int(key[0] if isinstance(key, (list, tuple)) else key)] = int(value)
            self.maps[spec_version] = parsed
            return parsed


def pool_range_job(session: Session, start: int, end: int, netuids: tuple[int, ...]) -> CollectionJob:
    """Resume the unfinished pool job for this range and netuid list, else queue one."""
    if start < 0 or end < start:
        raise ConfigError(f"range {start}..{end} is empty or negative")
    if not netuids:
        raise ConfigError("pool backfill needs at least one netuid")
    live, _hash = checkpoint(session)
    if live is not None and end > live:
        raise ConfigError(f"range end {end} is above the live checkpoint {live}; the live collector owns those heights")
    wanted = list(netuids)
    rows = session.scalars(
        select(CollectionJob)
        .where(
            CollectionJob.source == SOURCE,
            CollectionJob.kind == POOL_KIND,
            CollectionJob.start_block == start,
            CollectionJob.end_block == end,
            CollectionJob.status != "completed",
        )
        .order_by(CollectionJob.id)
    ).all()
    for job in rows:
        if (job.rate_limit or {}).get("netuids") == wanted:
            return job
    job = create_job(session, source=SOURCE, kind=POOL_KIND, start_block=start, end_block=end)
    job.rate_limit = {"netuids": wanted}
    return job


def _covers(life: _Life, height: int) -> bool:
    """True when registration is at or before the height and the lifecycle has not ended before it."""
    if life.registered_at_block > height:
        return False
    return life.ended_block is None or life.ended_block >= height


def _covering(lives: tuple[_Life, ...], netuid: int, height: int) -> _Life | None:
    found = [life for life in lives if life.netuid == netuid and _covers(life, height)]
    if not found:
        return None
    return max(found, key=lambda life: life.registered_at_block)


def _load_lives(session: Session, netuids: tuple[int, ...]) -> tuple[_Life, ...]:
    rows = session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.netuid.in_(netuids))).all()
    return tuple(
        _Life(int(row.id), int(row.netuid), int(row.registered_at_block), None if row.ended_block is None else int(row.ended_block))
        for row in rows
    )


def _stored_blocks(session: Session, heights: list[int]) -> dict[int, tuple[str, int | None]]:
    rows = session.execute(
        select(Block.block_number, Block.block_hash, Block.spec_version).where(Block.block_number.in_(heights))
    )
    return {int(number): (str(block_hash), None if spec is None else int(spec)) for number, block_hash, spec in rows}


async def _alpha_prices(market: MarketStateReader, height: int) -> dict[int, int]:
    try:
        return await market.alpha_prices_rao(height)
    except RuntimeUnsupported:
        return {}


async def _read_height(market, fees: _FeeMaps, height: int, block_hash: str, spec_version: int, netuids, lives) -> _ReadyHeight:
    infos, prices, fee_map = await asyncio.gather(
        market.dynamic_info_all(height),
        _alpha_prices(market, height),
        fees.rates(spec_version, height),
    )
    wanted = set(netuids)
    pools: list[_ReadyPool] = []
    for info in infos:
        if not isinstance(info, dict) or "netuid" not in info:
            continue
        netuid = int(info["netuid"])
        if netuid not in wanted:
            continue
        life = _covering(lives, netuid, height)
        if life is None:
            continue
        pools.append(
            _ReadyPool(
                life.id,
                PoolView(
                    netuid=netuid,
                    dynamic_info=json_safe(info),
                    spot_price_rao=prices.get(netuid),
                    fee_rate=fee_map.get(netuid),
                ),
            )
        )
    return _ReadyHeight(height, block_hash, spec_version, tuple(pools))


async def _gather_pools(reads: list, concurrency: int) -> list[tuple[int, object]]:
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def one(height: int, call) -> tuple[int, object]:
        async with semaphore:
            try:
                return height, await call
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                return height, exc

    return list(await asyncio.gather(*(one(height, call) for height, call in reads)))


def _apply_height(session: Session, job: CollectionJob, item: _ReadyHeight) -> int:
    bundle = BlockBundle(
        number=item.number,
        block_hash=item.block_hash,
        parent_hash="",
        block_time=datetime.now(timezone.utc),
        spec_version=item.spec_version,
        extrinsics=[],
        events=[],
    )
    added = 0
    for piece in item.pools:
        if session.get(SubnetPoolSnapshot, (item.number, piece.lifecycle_id)) is not None:
            continue
        lifecycle = session.get(SubnetLifecycle, piece.lifecycle_id)
        if lifecycle is None:
            continue
        _stage_pool(session, bundle, piece.pool, lifecycle)
        added += 1
    job.cursor = str(item.number + 1)
    _set_checkpoint(session, item.number, item.block_hash, item.spec_version, stream=f"pools_{job.id}")
    return added


def _commit_steps(engine, job_id: int, steps: list[tuple[int, _ReadyHeight | None]]) -> tuple[int, int]:
    added = 0
    skipped = 0
    with Session(engine) as session:
        job = session.get(CollectionJob, job_id)
        for number, item in steps:
            if item is None:
                job.cursor = str(number + 1)
                skipped += 1
                continue
            added += _apply_height(session, job, item)
        job.last_error = None
        session.commit()
    return added, skipped


def _pause_pool(engine, job_id: int, exc: BaseException, now) -> CollectionJob:
    with Session(engine) as session:
        job = session.get(CollectionJob, job_id)
        schedule_retry(job, exc, now=now or datetime.now(timezone.utc), jitter=0)
        job.last_error = type(exc).__name__
        session.commit()
        session.refresh(job)
        session.expunge(job)
        return job


async def run_pool_range(
    reader,
    engine,
    job_id: int,
    *,
    concurrency: int = POOL_CONCURRENCY,
    commit_every: int = POOL_COMMIT_EVERY,
    log_every: int = POOL_LOG_EVERY,
    retries: int = POOL_RETRIES,
    sleep=asyncio.sleep,
    now=None,
) -> CollectionJob:
    """Fill missing pool rows for one job. The block row and its spec version must already be stored.

    Three reads run together per height: dynamic info, alpha prices, and the fee map.
    The fee map is reused for every later height of the same spec. A rate limit halves
    concurrency. One height is retried, and a lasting failure pauses the job at that height.
    """
    if concurrency < 1 or concurrency > POOL_CONCURRENCY_CAP:
        raise ConfigError(f"concurrency must be from 1 to {POOL_CONCURRENCY_CAP}")
    try:
        _set_gather(concurrency)
        with Session(engine) as session:
            job = session.get(CollectionJob, job_id)
            if job is None:
                raise ConfigError(f"pool job {job_id} does not exist")
            if job.status in {"completed", "blocked"}:
                session.expunge(job)
                return job
            netuids = tuple(int(item) for item in (job.rate_limit or {}).get("netuids") or ())
            if not netuids:
                raise ConfigError(f"pool job {job_id} has no netuids")
            job.status = "running"
            job.attempt = int(job.attempt or 0) + 1
            session.commit()
            height, end = cursor_height(job), int(job.end_block)
        market = MarketStateReader(reader)
        fees = _FeeMaps(reader)
        current = concurrency
        backoff = 2.0
        rows = 0
        skipped = 0
        processed = 0
        logged = 0
        attempts: dict[int, int] = {}
        started = time.monotonic()
        while height <= end:
            window = list(range(height, min(height + commit_every, end + 1)))
            with Session(engine) as session:
                stored = _stored_blocks(session, window)
                lives = _load_lives(session, netuids)
            reads = []
            for number in window:
                row = stored.get(number)
                if row is None or row[1] is None:
                    continue
                block_hash, spec_version = row
                reads.append((number, _read_height(market, fees, number, block_hash, spec_version, netuids, lives)))
            pairs = await _gather_pools(reads, current) if reads else []
            by_height = {number: result for number, result in pairs}
            ready: list[tuple[int, _ReadyHeight | None]] = []
            failed: tuple[int, BaseException] | None = None
            for number in window:
                row = stored.get(number)
                if row is None or row[1] is None:
                    ready.append((number, None))
                    continue
                result = by_height[number]
                if isinstance(result, BaseException):
                    failed = (number, result)
                    break
                ready.append((number, result))
            if ready:
                added, missed = _commit_steps(engine, job_id, ready)
                rows += added
                skipped += missed
                processed += len(ready)
                height = ready[-1][0] + 1
                mark = processed // log_every
                if mark > logged or height > end:
                    logged = mark
                    elapsed = time.monotonic() - started
                    rate = processed / elapsed if elapsed else 0
                    log.info(
                        "pool backfill height=%s rows=%s blocks_per_s=%.2f skipped=%s",
                        height - 1,
                        rows,
                        rate,
                        skipped,
                    )
            if failed is None:
                if current < concurrency:
                    current = min(concurrency, current + 1)
                    _set_gather(current)
                backoff = 2.0
                continue
            fail_height, exc = failed
            if isinstance(exc, asyncio.CancelledError):
                raise exc
            height = fail_height
            if provider_limited(exc):
                _note_limit(max(1, current // 2))
                current = gather_batch()
                log.warning(
                    "pool backfill rate limit; concurrency %s at height %s",
                    current,
                    fail_height,
                )
                await sleep(backoff)
                backoff = min(30.0, backoff * 2)
                continue
            if not isinstance(exc, _TRANSIENT):
                log.warning("pool backfill paused at height %s: %s", fail_height, type(exc).__name__)
                return _pause_pool(engine, job_id, exc, now)
            attempts[fail_height] = attempts.get(fail_height, 0) + 1
            if attempts[fail_height] <= retries:
                log.warning(
                    "pool backfill retry height=%s error=%s",
                    fail_height,
                    type(exc).__name__,
                )
                await sleep(backoff)
                backoff = min(30.0, backoff * 2)
                continue
            log.warning("pool backfill paused at height %s: %s", fail_height, type(exc).__name__)
            return _pause_pool(engine, job_id, exc, now)
        with Session(engine) as session:
            job = session.get(CollectionJob, job_id)
            job.status = "completed"
            session.commit()
            session.refresh(job)
            session.expunge(job)
            return job
    finally:
        reset_gather_batch()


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
