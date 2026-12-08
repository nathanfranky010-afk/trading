"""Which subnets paper may trade, and which correlation row it may use.

Analytics writes pair rows for the top reserves only. Paper does not trade a
subnet that is absent from that set. A 7d row, an empty coefficient, and a
short sample are not a correlation. execution_enabled stays false.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models.btas import SubnetCorrelation
from app.risk.decision import MIN_CORRELATION_OBSERVATIONS

WINDOW = "24h"
METHOD = "pearson"
BASIS = "alpha_tao"


@dataclass(frozen=True)
class CorrelationRow:
    as_of_block: int
    window: str
    method: str
    basis: str
    lifecycle_a: int
    lifecycle_b: int
    coefficient: Decimal | None
    observations: int | None


def quote_block_window(cursor_block: int | None, watermark: int, max_blocks: int) -> tuple[int, int]:
    """Exclusive start and inclusive end. The span is at most `max_blocks`."""
    span = max(int(max_blocks), 1)
    if cursor_block is None:
        start = watermark - span
    else:
        start = max(int(cursor_block), watermark - span)
    return start, int(watermark)


def quote_query_start(cursor_block: int | None, watermark: int, max_blocks: int) -> int:
    """Start used to select quote rows. The lag-floor bar is included.

    `quote_block_window` is exclusive, so a buy exactly `max_blocks` behind the
    watermark would be left out. Callers that are about to process that bar
    need its quote.
    """
    start, _end = quote_block_window(cursor_block, watermark, max_blocks)
    floor = int(watermark) - max(int(max_blocks), 1)
    if start == floor:
        return floor - 1
    return start


def in_quote_window(block: int, start: int, end: int) -> bool:
    return start < int(block) <= end


def quote_candidates(signals, *, start: int, end: int, in_universe) -> list:
    """One traded signal per subnet and bar inside the window. Outside the universe is omitted."""
    chosen = []
    seen: set[tuple[int, int]] = set()
    for signal in signals:
        block = int(signal.as_of_block)
        lifecycle_id = int(signal.lifecycle_id)
        if not in_quote_window(block, start, end):
            continue
        if not in_universe(lifecycle_id, block):
            continue
        action = getattr(signal, "action", "")
        key = (lifecycle_id, block, action)
        if key in seen:
            continue
        seen.add(key)
        chosen.append(signal)
    return chosen


def universe_contains(rows: tuple[CorrelationRow, ...] | list[CorrelationRow], lifecycle_id: int, block: int) -> bool:
    """True when the lifecycle is in the latest 24h pearson publication at or before `block`."""
    published = _published_block(rows, block)
    if published is None:
        return False
    return any(
        row.as_of_block == published and lifecycle_id in (row.lifecycle_a, row.lifecycle_b)
        for row in rows
        if _pinned(row)
    )


def choose_correlation(
    rows: tuple[CorrelationRow, ...] | list[CorrelationRow],
    lifecycle_id: int,
    block: int,
    *,
    min_observations: int = MIN_CORRELATION_OBSERVATIONS,
) -> CorrelationRow | None:
    """Latest 24h pearson row at or before `block` with a coefficient and enough observations."""
    chosen: CorrelationRow | None = None
    for row in rows:
        if not _pinned(row) or row.as_of_block > block or lifecycle_id not in (row.lifecycle_a, row.lifecycle_b):
            continue
        if row.coefficient is None or row.observations is None or row.observations < min_observations:
            continue
        if chosen is None or row.as_of_block > chosen.as_of_block:
            chosen = row
    return chosen


def signal_outside_universe(session: Session, lifecycle_id: int, block: int) -> bool:
    published = _latest_published_block(session, block)
    if published is None:
        return True
    found = session.scalar(
        select(SubnetCorrelation.lifecycle_a)
        .where(
            SubnetCorrelation.as_of_block == published,
            SubnetCorrelation.window == WINDOW,
            SubnetCorrelation.method == METHOD,
            SubnetCorrelation.basis == BASIS,
            or_(SubnetCorrelation.lifecycle_a == lifecycle_id, SubnetCorrelation.lifecycle_b == lifecycle_id),
        )
        .limit(1)
    )
    return found is None


def stored_correlation(session: Session, lifecycle_id: int, block: int) -> tuple[Decimal | None, int | None]:
    row = session.scalars(
        select(SubnetCorrelation)
        .where(
            or_(SubnetCorrelation.lifecycle_a == lifecycle_id, SubnetCorrelation.lifecycle_b == lifecycle_id),
            SubnetCorrelation.as_of_block <= block,
            SubnetCorrelation.window == WINDOW,
            SubnetCorrelation.method == METHOD,
            SubnetCorrelation.basis == BASIS,
            SubnetCorrelation.coefficient.is_not(None),
            SubnetCorrelation.observations >= MIN_CORRELATION_OBSERVATIONS,
        )
        .order_by(SubnetCorrelation.as_of_block.desc())
        .limit(1)
    ).first()
    if row is None or row.coefficient is None:
        return None, None
    return row.coefficient, int(row.observations)


def _published_block(rows, block: int) -> int | None:
    published: int | None = None
    for row in rows:
        if _pinned(row) and row.as_of_block <= block and (published is None or row.as_of_block > published):
            published = row.as_of_block
    return published


def _pinned(row: CorrelationRow) -> bool:
    return row.window == WINDOW and row.method == METHOD and row.basis == BASIS


def _latest_published_block(session: Session, block: int) -> int | None:
    value = session.scalar(
        select(func.max(SubnetCorrelation.as_of_block)).where(
            SubnetCorrelation.window == WINDOW,
            SubnetCorrelation.method == METHOD,
            SubnetCorrelation.basis == BASIS,
            SubnetCorrelation.as_of_block <= block,
        )
    )
    return None if value is None else int(value)
