"""Stored-block continuity. A hole or a broken parent is not a continuous window."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    first: int
    last: int
    count: int


@dataclass(frozen=True)
class Gap:
    """Inclusive missing heights. `count` is last - first + 1."""

    first_missing: int
    last_missing: int
    count: int


@dataclass(frozen=True)
class AncestryBreak:
    block_number: int


@dataclass(frozen=True)
class Continuity:
    segments: tuple[Segment, ...]
    gaps: tuple[Gap, ...]
    breaks: tuple[AncestryBreak, ...]

    @property
    def continuous(self) -> bool:
        return len(self.segments) <= 1 and not self.gaps and not self.breaks


def inspect_blocks(rows: list[tuple[int, str, str | None]]) -> Continuity:
    """Rows are `(number, hash, parent_hash)` sorted by number, one row per height."""
    if not rows:
        return Continuity((), (), ())
    segments: list[Segment] = []
    gaps: list[Gap] = []
    breaks: list[AncestryBreak] = []
    start = rows[0][0]
    count = 1
    for (left, left_hash, _parent), (right, _right_hash, right_parent) in zip(rows, rows[1:]):
        if right == left + 1 and (right_parent is None or right_parent == left_hash):
            count += 1
            continue
        segments.append(Segment(start, left, count))
        if right > left + 1:
            missing = right - left - 1
            gaps.append(Gap(left + 1, right - 1, missing))
        else:
            breaks.append(AncestryBreak(right))
        start = right
        count = 1
    segments.append(Segment(start, rows[-1][0], count))
    return Continuity(tuple(segments), tuple(gaps), tuple(breaks))


def segment_containing(found: Continuity, height: int) -> Segment | None:
    """The parent-linked run that contains `height`. A height inside a gap has none."""
    for segment in found.segments:
        if segment.first <= height <= segment.last:
            return segment
    return None


def window_continuous(rows: list[tuple[int, str, str | None]], start: int, end: int) -> bool:
    """True only when every height from start through end is stored and parent-linked."""
    if end < start:
        return False
    chosen = [row for row in rows if start <= row[0] <= end]
    if len(chosen) != end - start + 1:
        return False
    return inspect_blocks(chosen).continuous and chosen[0][0] == start and chosen[-1][0] == end


def missing_count(first: int, last: int, stored: int) -> int:
    """Heights absent from an inclusive interval. A continuous interval returns 0."""
    return last - first + 1 - stored


def catch_up_seconds(backlog: int, committed_per_second: float, incoming_per_second: float) -> float | None:
    """Seconds to catch a moving head. None unless commits outrun new blocks."""
    if backlog < 0 or committed_per_second < 0 or incoming_per_second < 0:
        return None
    net = committed_per_second - incoming_per_second
    if net <= 0:
        return None
    return backlog / net


def percentile(samples: list[float], percent: float) -> float | None:
    """Nearest-rank percentile. An empty sample is unmeasured."""
    if not samples or percent <= 0 or percent > 100:
        return None
    ordered = sorted(samples)
    index = max(0, math.ceil(percent / 100 * len(ordered)) - 1)
    return ordered[index]
