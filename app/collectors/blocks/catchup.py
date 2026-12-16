"""Fill the live stream from its checkpoint to the finalized head. Read-only chain access."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Callable

from sqlalchemy.orm import Session

from app.blockchain.market import MarketStateReader
from app.collectors.blocks.loop import Header, ingest
from app.collectors.blocks.store import checkpoint
from app.database.partitions import ensure_block_span

BATCH = 24
NEAR_HEAD = 5
LOG_EVERY = 50
_LIMIT_MARKERS = (
    "budget_exhausted",
    "load_shed",
    "historical_references",
    "historical_work",
    "eligible_backends_exhausted",
)
_gather_batch = BATCH
_provider_limits = 0

log = logging.getLogger("btis.collectors")


def provider_limited(exc: BaseException) -> bool:
    text = str(exc)
    return any(marker in text for marker in _LIMIT_MARKERS)


def gather_batch() -> int:
    """Heights fetched together. A provider limit drops this to one until catch-up finishes."""
    return _gather_batch


def provider_limits() -> int:
    return _provider_limits


def reset_gather_batch() -> None:
    global _gather_batch, _provider_limits
    _gather_batch = BATCH
    _provider_limits = 0


def _set_gather(concurrency: int) -> None:
    global _gather_batch
    _gather_batch = max(1, concurrency)


def _note_limit(concurrency: int) -> None:
    global _provider_limits
    _set_gather(concurrency)
    _provider_limits += 1


def live_pace(collection, *, historical: bool = False) -> dict:
    """Keyword arguments for `catch_up` from collection settings."""
    return {
        "batch": collection.backfill_concurrency if historical else collection.live_concurrency,
        "interval": collection.live_request_interval_seconds,
        "limit_backoff": collection.live_limit_backoff_seconds,
        "limit_backoff_cap": collection.live_limit_backoff_cap_seconds,
    }


async def catch_up(
    reader,
    engine,
    market: MarketStateReader | None = None,
    *,
    batch: int | None = None,
    interval: float = 0,
    limit_backoff: float = 2,
    limit_backoff_cap: float = 30,
    near_head: int = NEAR_HEAD,
    source: str = "backfill",
    progress: Callable[[int], object] | None = None,
    sleep: Callable[[float], object] = asyncio.sleep,
    after_commit=None,
    on_stored=None,
) -> int:
    """Fetch up to `batch` heights together, store them in order, and commit each block.

    An empty checkpoint means there is nothing to resume, so nothing is fetched. A stop between
    blocks leaves the checkpoint on the last committed block. `progress(head)` runs after each commit.
    A traffic-policy refusal waits and retries the uncommitted tail on the same connection.
    """
    market = market or MarketStateReader(reader)
    size = gather_batch() if batch is None else max(1, batch)
    started = time.monotonic()
    stored = 0
    while True:
        head = await reader.finalized_height()
        with Session(engine) as session:
            last, _hash = checkpoint(session)
        if last is None or head - last <= near_head:
            reset_gather_batch()
            log.info("caught up", extra={"stream": "live_blocks", "height": last, "head": head, "rows": stored})
            return stored
        pending = list(range(last + 1, head + 1))
        current = size
        backoff = limit_backoff
        while pending:
            window = pending[:current]
            pairs = await _gather_heights(reader, window, market, current, interval, sleep)
            ready, failed = _prefix(pairs)
            if ready:
                with Session(engine) as session:
                    ensure_block_span(session.connection(), ready[0].number, ready[-1].number + 1)
                    session.commit()
                stored = _commit_in_order(
                    engine,
                    ready,
                    source=source,
                    progress=progress,
                    head=head,
                    started=started,
                    stored=stored,
                    on_stored=on_stored,
                )
                if after_commit is not None:
                    await after_commit(ready)
            if failed is None:
                pending = pending[len(window) :]
                if current < size:
                    current = min(size, current + 1)
                    _set_gather(current)
                backoff = limit_backoff
                continue
            if isinstance(failed, asyncio.CancelledError):
                raise failed
            if provider_limited(failed):
                _note_limit(max(1, current // 2))
                current = gather_batch()
                log.warning(
                    "archive rate limit; waiting %.0fs at concurrency %s: %s",
                    backoff,
                    current,
                    str(failed)[:300],
                    extra={"stream": "live_blocks", "status": "backoff", "concurrency": current},
                )
                await sleep(backoff)
                backoff = min(limit_backoff_cap, backoff * 2)
                pending = pending[len(ready) :]
                continue
            raise failed


def _prefix(pairs: list[tuple[int, object]]) -> tuple[list, BaseException | None]:
    ready = []
    for _height, result in pairs:
        if isinstance(result, BaseException):
            return ready, result
        ready.append(result)
    return ready, None


async def _gather_heights(reader, heights: list[int], market, concurrency: int, interval: float, sleep) -> list[tuple[int, object]]:
    """Read heights together. Results stay in height order even when later reads finish first."""
    semaphore = asyncio.Semaphore(max(1, concurrency))
    gate = asyncio.Lock()
    earliest = 0.0

    async def one(height: int) -> tuple[int, object]:
        nonlocal earliest
        if interval > 0:
            async with gate:
                now = time.monotonic()
                delay = earliest - now
                earliest = max(earliest, now) + interval
            if delay > 0:
                await sleep(delay)
        async with semaphore:
            try:
                return height, await reader_bundle(reader, height, market)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                return height, exc

    return list(await asyncio.gather(*(one(height) for height in heights)))


def _commit_in_order(engine, bundles, *, source: str, progress, head: int, started: float, stored: int, on_stored=None) -> int:
    for bundle in bundles:
        with Session(engine) as session:
            ingest(session, bundle, source=source)
            session.commit()
        if on_stored is not None:
            on_stored(engine, bundle.number)
        stored += 1
        if progress is not None:
            progress(head)
        if stored % LOG_EVERY == 0:
            elapsed = time.monotonic() - started
            rate = elapsed / stored
            from app.blockchain.rpc_pace import pace, samples

            measured = pace(
                [seconds for _method, seconds in samples()],
                blocks=stored,
                elapsed_seconds=elapsed,
                retries=provider_limits(),
            )
            fields = {
                "stream": "live_blocks",
                "height": bundle.number,
                "head": head,
                "spec_version": getattr(bundle, "spec_version", None),
                "concurrency": gather_batch(),
            }
            if measured is not None:
                fields["pace"] = measured
            log.info("catching up %.2fs/block", rate, extra=fields)
    return stored


async def reader_bundle(reader, height: int, market: MarketStateReader):
    from app.collectors.blocks.service import assemble

    return await assemble(reader, Header(height, "", None), market)
