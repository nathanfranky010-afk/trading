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


def _limit_gather() -> None:
    global _gather_batch, _provider_limits
    _gather_batch = 1
    _provider_limits += 1


async def catch_up(
    reader,
    engine,
    market: MarketStateReader | None = None,
    *,
    batch: int | None = None,
    near_head: int = NEAR_HEAD,
    source: str = "backfill",
    progress: Callable[[int], object] | None = None,
) -> int:
    """Fetch `batch` heights at once, store them in order, and commit each block with the checkpoint.

    An empty checkpoint means there is nothing to resume, so nothing is fetched. A stop between
    blocks leaves the checkpoint on the last committed block. `progress(head)` runs after each commit.
    """
    from app.core.errors import ChainUnavailable

    market = market or MarketStateReader(reader)
    size = gather_batch() if batch is None else batch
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
        for first in range(last + 1, head + 1, size):
            heights = list(range(first, min(first + size, head + 1)))
            try:
                bundles = await asyncio.gather(*(reader_bundle(reader, height, market) for height in heights))
            except ChainUnavailable as exc:
                if provider_limited(exc) and size > 1:
                    _limit_gather()
                raise
            with Session(engine) as session:
                ensure_block_span(session.connection(), heights[0], heights[-1] + 1)
                session.commit()
            for bundle in bundles:
                with Session(engine) as session:
                    ingest(session, bundle, source=source)
                    session.commit()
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
                        "spec_version": bundle.spec_version,
                    }
                    if measured is not None:
                        fields["pace"] = measured
                    log.info("catching up %.2fs/block", rate, extra=fields)


async def reader_bundle(reader, height: int, market: MarketStateReader):
    from app.collectors.blocks.service import assemble

    return await assemble(reader, Header(height, "", None), market)
