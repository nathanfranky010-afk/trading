"""Name the database a page is reading, and the newest stored block. This module only reads."""

from __future__ import annotations

import html

from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.database.models.schema import Block


def source_line(session: Session, *, kind: str) -> str:
    """One line: live or historical, the database name, and the latest block time."""
    label = "Live worker data" if kind == "live" else "Historical simulations"
    name = _database_name(session)
    block, stamp = _latest_block(session)
    height = "none" if block is None else str(block)
    when = "no stored block" if stamp is None else stamp.isoformat()
    return (
        f'<p class="note">Data source: {html.escape(label)}. '
        f"Database {html.escape(name)}. "
        f"Latest block {html.escape(height)} at {html.escape(when)}.</p>"
    )


def _database_name(session: Session) -> str:
    try:
        bind = session.get_bind()
        url = getattr(bind, "url", None)
        name = make_url(str(url)).database if url is not None else None
    except Exception:
        return "unknown"
    return name or "unknown"


def _latest_block(session: Session) -> tuple[int | None, object]:
    try:
        row = session.execute(select(Block.block_number, Block.block_time).order_by(Block.block_number.desc()).limit(1)).first()
    except Exception:
        return None, None
    if row is None:
        return None, None
    return int(row[0]), row[1]
