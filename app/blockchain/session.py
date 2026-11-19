"""Checkpoint updates happen only after a read succeeds."""

from __future__ import annotations

from dataclasses import dataclass

from app.blockchain.ports import ChainReader
from app.core.errors import ChainUnavailable


@dataclass
class Checkpoint:
    last_block: int | None = None
    last_hash: str | None = None


async def observe_finalized(reader: ChainReader, checkpoint: Checkpoint) -> int:
    """Return the finalized height. A failed read leaves the checkpoint unchanged."""
    try:
        height = await reader.finalized_height()
    except ChainUnavailable:
        raise
    if not isinstance(height, int):
        raise ChainUnavailable("finalized height was not an integer")
    return height


def commit_height(checkpoint: Checkpoint, height: int, block_hash: str) -> None:
    checkpoint.last_block = height
    checkpoint.last_hash = block_hash
