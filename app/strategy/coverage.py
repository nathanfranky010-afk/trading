"""Point-in-time bounds for one strategy decision.

The decision block is the latest block the pass actually reads. A collected
block past the candle, flow, or whale checkpoint is not that decision.
"""

from __future__ import annotations

from datetime import datetime, timedelta

HISTORY_STREAMS = ("analytics_candles", "analytics_flows", "analytics_whales")
BAR_INTERVAL = "5m"
BAR = timedelta(minutes=5)
# One timer run evaluates at most this many new bar decisions, then commits.
DECISION_BOUND = 8


def coverage_limit(
    ingestion_block: int,
    analytics_blocks: dict[str, int | None],
    segment: tuple[int, int] | None = None,
) -> int | None:
    """The latest block a pass may treat as evaluated, or None when warm-up is not verified.

    Candle, flow, and whale checkpoints must all be present. A present checkpoint
    lowers the limit, including zero. The result stays inside `segment` when one
    is given, and never crosses a hole into an older run.
    """
    if any(analytics_blocks.get(name) is None for name in HISTORY_STREAMS):
        return None
    limit = ingestion_block
    for name in HISTORY_STREAMS:
        limit = min(limit, int(analytics_blocks[name]))
    if segment is not None:
        first, last = segment
        if limit < first:
            return None
        limit = min(limit, last)
    return limit


def closed_starts(observed: tuple[datetime, ...] | list[datetime], as_of: datetime) -> tuple[datetime, ...]:
    """Finished 5-minute starts, oldest first. A missing start stays in the grid.

    A bucket is finished when its end is at or before `as_of`. The grid begins
    at the first finished stored start and ends at the last. It does not invent
    starts before the first stored bucket.
    """
    closed = sorted(start for start in observed if start + BAR <= as_of)
    if not closed:
        return ()
    grid: list[datetime] = []
    start = closed[0]
    last = closed[-1]
    while start <= last:
        grid.append(start)
        start += BAR
    return tuple(grid)


def next_decisions(
    *,
    watermark: int | None,
    limit_block: int,
    limit_time: datetime,
    blocks: tuple[tuple[int, datetime], ...] | list[tuple[int, datetime]],
    bar_ends: tuple[datetime, ...] | list[datetime],
    bound: int = DECISION_BOUND,
) -> tuple[int, ...]:
    """Decision blocks after `watermark`, oldest first, at most `bound`.

    The first pass evaluates the coverage block. A later pass evaluates the
    next finished bar: the first stored block at or after the bar end. A bar
    with no stored block stops the batch, so a later bar is not reached by
    skipping the gap. The coverage block is never passed.
    """
    if bound < 1:
        return ()
    if watermark is not None and limit_block <= watermark:
        return ()
    if watermark is None:
        return (limit_block,)
    if not bar_ends:
        return ()
    chosen: list[int] = []
    ordered = tuple(sorted(blocks))
    for end in sorted(end for end in bar_ends if end <= limit_time):
        decision = next((number for number, moment in ordered if moment >= end and number <= limit_block), None)
        if decision is None:
            break
        if decision <= watermark:
            continue
        if chosen and decision == chosen[-1]:
            continue
        chosen.append(decision)
        if len(chosen) >= bound:
            break
    return tuple(chosen)
