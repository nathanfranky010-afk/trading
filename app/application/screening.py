"""Subnet screening from stored scores. No web framework and no database driver."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol


@dataclass(frozen=True)
class Gate:
    kind: str
    stream: str | None
    last_block: int | None
    updated_at: datetime | None


@dataclass(frozen=True)
class WorkerFact:
    sampled_at: datetime | None
    lag_blocks: int | None


class ScreeningReader(Protocol):
    def gate(self, *, consistent: bool, stream: str) -> Gate:
        """Whether stored analytics can be read. This does not collect or score."""

    def ranked(self, limit: int) -> tuple[dict, ...]:
        """Scored rows at the latest stored block, in rank order."""

    def latest(self, lifecycle_id: int) -> dict | None:
        """The newest stored score for one lifecycle, scored or excluded."""

    def components(self, lifecycle_id: int, as_of_block: int, score_version: str) -> tuple[dict, ...]:
        """Factor rows for one stored score."""

    def worker(self, stream: str) -> WorkerFact:
        """The latest analytics sample. A missing sample stays missing."""


@dataclass(frozen=True)
class ScreenResult:
    status: str
    rows: tuple[dict, ...] = ()
    components: tuple[dict, ...] = ()
    coverage: dict | None = None


def screen(
    reader: ScreeningReader,
    *,
    stream: str,
    limit: int,
    sort: str,
    consistent: bool,
    now: datetime,
    stale_after: timedelta,
    stall_after: timedelta,
) -> ScreenResult:
    if sort != "rank":
        return ScreenResult("invalid_sort")
    gate = reader.gate(consistent=consistent, stream=stream)
    if gate.kind != "ready":
        return ScreenResult(gate.kind)
    fact = reader.worker(stream)
    return ScreenResult(
        "ok",
        reader.ranked(limit),
        (),
        _coverage(gate, fact, now, stale_after, stall_after),
    )


def screen_one(
    reader: ScreeningReader,
    *,
    stream: str,
    lifecycle_id: int,
    consistent: bool,
    now: datetime,
    stale_after: timedelta,
    stall_after: timedelta,
    pin_block: int | None = None,
    pin_version: str | None = None,
    pin_revision: int | None = None,
) -> ScreenResult:
    """Legacy callers omit the pin and still read `latest`.

    A research caller passes the publication block, score version, and revision.
    That read does not follow a newer row.
    """
    gate = reader.gate(consistent=consistent, stream=stream)
    if gate.kind != "ready":
        return ScreenResult(gate.kind)
    if pin_block is None:
        row = reader.latest(lifecycle_id)
    else:
        row = reader.pinned(lifecycle_id, pin_block, pin_version or "", int(pin_revision or 1))
    if row is None:
        return ScreenResult("not_found")
    parts = reader.components(lifecycle_id, int(row["as_of_block"]), str(row["score_version"]))
    fact = reader.worker(stream)
    return ScreenResult("ok", (row,), parts, _coverage(gate, fact, now, stale_after, stall_after))


def _coverage(
    gate: Gate,
    fact: WorkerFact,
    now: datetime,
    stale_after: timedelta,
    stall_after: timedelta,
) -> dict:
    return {
        "stream": gate.stream,
        "last_block": gate.last_block,
        "freshness": _freshness(fact.sampled_at, gate.updated_at, now, stale_after, stall_after),
        "lag_blocks": fact.lag_blocks,
    }


def _freshness(
    sampled_at: datetime | None,
    updated_at: datetime | None,
    now: datetime,
    stale_after: timedelta,
    stall_after: timedelta,
) -> str:
    """`stale` when a stored sample or checkpoint is older than the existing limits."""
    sample_old = sampled_at is not None and now - sampled_at > stale_after
    checkpoint_old = updated_at is not None and now - updated_at > stall_after
    if sampled_at is None and updated_at is None:
        return "unknown"
    if sampled_at is None:
        return "stale" if checkpoint_old else "unknown"
    if sample_old or checkpoint_old:
        return "stale"
    return "current"
