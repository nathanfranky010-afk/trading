"""Bounded parameter search. The holdout stays sealed while a trial is scored."""

from __future__ import annotations

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from app.core.errors import ConfigError


class HoldoutSealed(ConfigError):
    """Raised when a trial asks for rows after the training end."""


@dataclass(frozen=True)
class Row:
    block: int
    value: int


@dataclass(frozen=True)
class Axis:
    name: str
    low: int
    high: int
    step: int = 1


@dataclass(frozen=True)
class Trial:
    index: int
    params: dict[str, int]
    score: Decimal | None
    status: str
    reason: str | None


@dataclass(frozen=True)
class SearchResult:
    trials: tuple[Trial, ...]
    selected_index: int | None
    seed: int
    budget: int
    trial_count: int
    warning: str
    holdout_score: None = None


class TrainView:
    """Rows at or before the training end. Later rows have no reader."""

    def __init__(self, rows: tuple[Row, ...], train_end: int) -> None:
        self._train = tuple(row for row in rows if row.block <= train_end)
        self._holdout = tuple(row for row in rows if row.block > train_end)

    def rows(self) -> tuple[Row, ...]:
        return self._train

    def holdout(self) -> tuple[Row, ...]:
        raise HoldoutSealed("holdout is sealed during selection")


Objective = Callable[[TrainView, dict[str, int]], Decimal | None]


def search(
    view: TrainView,
    axes: tuple[Axis, ...],
    objective: Objective,
    *,
    method: str,
    budget: int,
    seed: int,
) -> SearchResult:
    """Score training rows only. Every attempt is kept, including a failure."""
    if budget <= 0:
        raise ConfigError("budget must be positive")
    if method not in {"grid", "random"}:
        raise ConfigError("unknown search method")
    grid = tuple(_values(axis) for axis in axes)
    draws = _grid(axes, grid) if method == "grid" else _random(axes, grid, budget, seed)
    trials: list[Trial] = []
    for params in draws:
        if len(trials) >= budget:
            break
        trials.append(_score(view, objective, len(trials), params))
    selected = _earliest_best(trials)
    return SearchResult(
        tuple(trials),
        selected,
        seed,
        budget,
        len(trials),
        "scores were computed on the training window; the selection is not an out-of-sample result",
        None,
    )


def _values(axis: Axis) -> tuple[int, ...]:
    if axis.step <= 0 or axis.low > axis.high:
        raise ConfigError("search axis is not bounded")
    return tuple(range(axis.low, axis.high + 1, axis.step))


def _grid(axes: tuple[Axis, ...], grid: tuple[tuple[int, ...], ...]) -> tuple[dict[str, int], ...]:
    found: list[dict[str, int]] = [{}]
    for axis, values in zip(axes, grid):
        found = [{**params, axis.name: value} for params in found for value in values]
    return tuple(found)


def _random(
    axes: tuple[Axis, ...],
    grid: tuple[tuple[int, ...], ...],
    budget: int,
    seed: int,
) -> tuple[dict[str, int], ...]:
    rng = random.Random(seed)
    draws: list[dict[str, int]] = []
    for _ in range(budget):
        draws.append({axis.name: rng.choice(values) for axis, values in zip(axes, grid)})
    return tuple(draws)


def _score(view: TrainView, objective: Objective, index: int, params: dict[str, int]) -> Trial:
    try:
        score = objective(view, params)
    except HoldoutSealed:
        raise
    except ConfigError as exc:
        return Trial(index, params, None, "failed", str(exc))
    if score is None:
        return Trial(index, params, None, "failed", "no score")
    return Trial(index, params, score, "completed", None)


def _earliest_best(trials: list[Trial]) -> int | None:
    best: int | None = None
    for trial in trials:
        if trial.score is None:
            continue
        if best is None or trial.score > trials[best].score:  # type: ignore[operator]
            best = trial.index
    return best
