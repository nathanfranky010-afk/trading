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

log = logging.getLogger("btis.collectors")


async def catch_up(
    reader,
    engine,
    market: MarketStateReader | None = None,
    *,
    batch: int = BATCH,
    near_head: int = NEAR_HEAD,
    source: str = "backfill",
    progress: Callable[[int], object] | None = None,
) -> int:
    """Fetch `batch` heights at once, store them in order, and commit each block with the checkpoint.

    An empty checkpoint means there is nothing to resume, so nothing is fetched. A stop between
    blocks leaves the checkpoint on the last committed block. `progress(head)` runs after each commit.
    """
    market = market or MarketStateReader(reader)
    started = time.monotonic()
    stored = 0
    while True:
        head = await reader.finalized_height()
        with Session(engine) as session:
            last, _hash = checkpoint(session)
        if last is None or head - last <= near_head:
            log.info("caught up", extra={"stream": "live_blocks", "height": last, "head": head, "rows": stored})
            return stored
        for first in range(last + 1, head + 1, batch):
            heights = list(range(first, min(first + batch, head + 1)))
            bundles = await asyncio.gather(*(reader_bundle(reader, height, market) for height in heights))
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
                    rate = (time.monotonic() - started) / stored
                    log.info(
                        "catching up %.2fs/block",
                        rate,
                        extra={"stream": "live_blocks", "height": bundle.number, "head": head, "spec_version": bundle.spec_version},
                    )


async def reader_bundle(reader, height: int, market: MarketStateReader):
    from app.collectors.blocks.service import assemble

    return await assemble(reader, Header(height, "", None), market)
