"""Load stored block links for a continuity check. This does not write blocks."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.continuity import Continuity, inspect_blocks, segment_containing
from app.collectors.continuity import Segment
from app.database.models import Block


def load_links(session: Session) -> list[tuple[int, str, str | None]]:
    return [
        (int(number), str(block_hash), parent_hash)
        for number, block_hash, parent_hash in session.execute(
            select(Block.block_number, Block.block_hash, Block.parent_hash).order_by(Block.block_number)
        )
    ]


def segment_at(session: Session, height: int) -> tuple[Segment | None, Continuity]:
    found = inspect_blocks(load_links(session))
    return segment_containing(found, height), found
