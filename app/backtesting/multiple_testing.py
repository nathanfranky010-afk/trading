"""Deflated Sharpe and the probability of backtest overfitting.

Bailey and Lopez de Prado, SSRN 2460551.
Bailey, Borwein, Lopez de Prado, and Zhu, SSRN 2326253.

The holdout is not an input to these functions. Callers score it once, after
the trial registry is closed.
"""

from __future__ import annotations

import math
from statistics import NormalDist, fmean, pstdev

EULER = 0.5772156649015329
NORMAL = NormalDist()


def deflated_sharpe(
    sharpe: float,
    *,
    n_trials: int,
    sample_length: int,
    skew: float,
    kurtosis: float,
    trial_sharpes: tuple[float, ...] = (),
) -> float | None:
    """Probability that the Sharpe beats the expected maximum under the null.

    `kurtosis` is the non-excess moment. A normal sample has kurtosis 3.
    `n_trials` of 1 has no selection maximum, so the benchmark Sharpe is 0.
    A longer trial list raises that benchmark and lowers the probability.
    """
    if n_trials < 1 or sample_length < 2:
        return None
    width = 1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe * sharpe
    if width <= 0.0:
        return None
    benchmark = 0.0 if n_trials == 1 else _expected_maximum(n_trials, sharpe, sample_length, skew, kurtosis, trial_sharpes)
    if benchmark is None:
        return None
    statistic = (sharpe - benchmark) * math.sqrt(sample_length - 1) / math.sqrt(width)
    return NORMAL.cdf(statistic)


def probability_of_overfitting(
    returns_by_trial: tuple[tuple[float, ...], ...], *, metric: str = "sharpe", require_all_splits: bool = False,
) -> float | None:
    """Share of combinatorial splits where the in-sample winner is below the out-of-sample median.

    Needs at least 4 trials and 16 observations so the slices are non-empty.
    """
    if metric not in {"sharpe", "net_pnl"}:
        raise ValueError("unknown selection metric")
    if len(returns_by_trial) < 4:
        return None
    length = len(returns_by_trial[0])
    if length < 16 or any(len(row) != length for row in returns_by_trial):
        return None
    slices = 4
    # Cover the last observations too when the length isn't divisible by four.
    groups = [range(index * length // slices, (index + 1) * length // slices) for index in range(slices)]
    below = 0
    total = 0
    for mask in range(1, (1 << slices) - 1):
        chosen = [index for index in range(slices) if mask & (1 << index)]
        if len(chosen) != slices // 2:
            continue
        inside = [offset for index in chosen for offset in groups[index]]
        outside = [offset for index in range(slices) if index not in chosen for offset in groups[index]]
        if metric == "net_pnl":
            # Keep integer P&L exact, even when alternatives differ by a single rao.
            in_scores = [sum(row[i] for i in inside) for row in returns_by_trial]
            out_scores = [sum(row[i] for i in outside) for row in returns_by_trial]
        else:
            in_scores = [_sharpe_of(row, inside) for row in returns_by_trial]
            out_scores = [_sharpe_of(row, outside) for row in returns_by_trial]
        if any(score is None for score in in_scores + out_scores):
            if require_all_splits:
                return None
            continue
        winner = max(range(len(in_scores)), key=lambda index: (in_scores[index], -index))
        # Strictly below-median midrank, with the same registry-order tie break as selection.
        lower = sum(x < out_scores[winner] for x in out_scores)
        higher = sum(x > out_scores[winner] for x in out_scores)
        below += lower < higher
        total += 1
    if total == 0:
        return None
    return below / total


def sharpe_ratio(values: tuple[float, ...]) -> float | None:
    if len(values) < 2:
        return None
    scale = pstdev(values)
    if scale == 0.0:
        return None
    return fmean(values) / scale


def sample_skew(values: tuple[float, ...]) -> float:
    return _moment(values, 3)


def sample_kurtosis(values: tuple[float, ...]) -> float:
    """Non-excess kurtosis. A normal sample is about 3."""
    return _moment(values, 4)


def _expected_maximum(
    n_trials: int,
    sharpe: float,
    sample_length: int,
    skew: float,
    kurtosis: float,
    trial_sharpes: tuple[float, ...],
) -> float | None:
    if n_trials < 2:
        return 0.0
    if len(trial_sharpes) >= 2:
        dispersion = pstdev(trial_sharpes) ** 2
    else:
        width = 1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe * sharpe
        if width <= 0.0 or sample_length < 2:
            return None
        dispersion = width / (sample_length - 1)
    if dispersion < 0.0:
        return None
    first = NORMAL.inv_cdf(1.0 - 1.0 / n_trials)
    second = NORMAL.inv_cdf(1.0 - math.exp(-1.0) / n_trials)
    return math.sqrt(dispersion) * ((1.0 - EULER) * first + EULER * second)


def _moment(values: tuple[float, ...], power: int) -> float:
    if len(values) < 2:
        return 0.0
    mean = fmean(values)
    variance = sum((item - mean) ** 2 for item in values) / len(values)
    if variance == 0.0:
        return 0.0
    scale = math.sqrt(variance)
    return sum(((item - mean) / scale) ** power for item in values) / len(values)


def _sharpe_of(row: tuple[float, ...], indexes: list[int]) -> float | None:
    return sharpe_ratio(tuple(row[index] for index in indexes))
