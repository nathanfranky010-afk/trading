"""Decide whether a finalized header is a duplicate, a gap, or a fork."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.collectors.blocks.decode import BlockBundle
from app.collectors.blocks.store import checkpoint, rewind_above, stage_block
from app.core.errors import QualityError


@dataclass(frozen=True)
class Header:
    number: int
    parent_hash: str
    block_hash: str | None = None


def plan(last_block: int | None, last_hash: str | None, header: Header) -> str:
    if last_block is None:
        return "accept"
    if header.number == last_block + 1 and header.parent_hash == last_hash:
        return "accept"
    if header.number > last_block + 1:
        return "gap"
    if header.number == last_block and header.block_hash == last_hash:
        return "duplicate"
    return "rewind"


async def next_header(subscription, poll, timeout: float) -> Header | None:
    """Prefer the finalized subscription. Poll after three block times of silence."""
    try:
        return await asyncio.wait_for(anext(subscription), timeout)
    except asyncio.TimeoutError:
        return await poll()
    except StopAsyncIteration:
        return None


def ingest(
    session: Session,
    bundle: BlockBundle,
    *,
    source: str = "live",
    bundles: dict[int, BlockBundle] | None = None,
) -> str:
    """Fill a gap, rewind a parent mismatch, then stage the block. The caller commits."""
    while True:
        last_block, last_hash = checkpoint(session)
        header = Header(bundle.number, bundle.parent_hash, bundle.block_hash)
        action = plan(last_block, last_hash, header)
        if action == "duplicate":
            return "duplicate"
        if action == "gap":
            if last_block is None or bundles is None or (last_block + 1) not in bundles:
                raise QualityError("gap cannot be filled from the available blocks")
            stage_block(session, bundles[last_block + 1], source=source)
            continue
        if action == "rewind":
            kept = rewind_above(session, bundle.parent_hash)
            if kept is None:
                raise QualityError("parent hash is not a stored block")
            continue
        return stage_block(session, bundle, source=source)
