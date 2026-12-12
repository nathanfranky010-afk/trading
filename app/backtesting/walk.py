"""Chronological folds. Training rows stop before the test segment."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import ConfigError


@dataclass(frozen=True)
class Observation:
    block: int
    label_end: int
    value: int


@dataclass(frozen=True)
class FoldRecord:
    index: int
    train_start: int
    train_end: int
    validation_start: int | None
    validation_end: int | None
    test_start: int
    test_end: int
    embargo_blocks: int
    purged_blocks: tuple[int, ...]
    params: dict[str, int]
    source_version: str
    test_pnl_tao_rao: int | None


@dataclass(frozen=True)
class WalkForward:
    folds: tuple[FoldRecord, ...]
    initial_capital_rao: int
    out_of_sample_equity_tao_rao: int | None


def require_past(rows: tuple[Observation, ...], test_start: int) -> None:
    """Reject a training row whose block or label reaches the test segment."""
    for row in rows:
        if row.block >= test_start or row.label_end >= test_start:
            raise ConfigError("future data in training")


def walk(
    samples: tuple[Observation, ...],
    *,
    mode: str,
    train_blocks: int,
    test_blocks: int,
    validation_blocks: int = 0,
    embargo: int = 0,
    source_version: str,
    initial_capital_rao: int,
    select,
    score_test,
) -> WalkForward:
    """Freeze each fold's parameters before scoring its test segment."""
    if mode not in {"rolling", "expanding"}:
        raise ConfigError("unknown walk mode")
    if train_blocks <= 0 or test_blocks <= 0 or validation_blocks < 0 or embargo < 0:
        raise ConfigError("window must be positive")
    ordered = tuple(sorted(samples, key=lambda row: (row.block, row.label_end)))
    for earlier, later in zip(ordered, ordered[1:]):
        if earlier.block == later.block:
            raise ConfigError("duplicate block")
    train_end = train_blocks
    folds: list[FoldRecord] = []
    seen: set[int] = set()
    equity = initial_capital_rao
    missing = False
    while True:
        test_lo = train_end + embargo + validation_blocks
        test_hi = test_lo + test_blocks
        train_lo = 0 if mode == "expanding" else train_end - train_blocks
        if train_lo < 0 or test_hi > len(ordered):
            break
        candidates = ordered[train_lo:train_end]
        test_rows = ordered[test_lo:test_hi]
        test_start = test_rows[0].block
        # An outcome in the embargo or validation segment is already outside training.
        first_protected = ordered[train_end].block
        purged = tuple(row.block for row in candidates if row.block >= first_protected or row.label_end >= first_protected)
        train_rows = tuple(row for row in candidates if row.block not in set(purged))
        require_past(train_rows, first_protected)
        for row in test_rows:
            if row.block in seen:
                raise ConfigError("duplicate test block")
            seen.add(row.block)
        validation = ordered[train_end + embargo : test_lo]
        params = dict(select(train_rows))
        pnl = score_test(test_rows, params)
        folds.append(
            FoldRecord(
                len(folds),
                candidates[0].block,
                candidates[-1].block,
                validation[0].block if validation else None,
                validation[-1].block if validation else None,
                test_start,
                test_rows[-1].block,
                embargo,
                purged,
                params,
                source_version,
                pnl,
            )
        )
        if pnl is None:
            missing = True
        elif not missing:
            equity += pnl
        train_end = test_hi if mode == "expanding" else train_end + test_blocks
    return WalkForward(tuple(folds), initial_capital_rao, None if missing or not folds else equity)
