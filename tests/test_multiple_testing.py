"""Deflated Sharpe and overfitting probability against the published formulas."""

from __future__ import annotations

import math
from statistics import NormalDist

from app.backtesting.multiple_testing import (
    EULER,
    deflated_sharpe,
    probability_of_overfitting,
    sample_kurtosis,
    sample_skew,
    sharpe_ratio,
)

NORMAL = NormalDist()


def _by_hand(sharpe: float, n_trials: int, sample_length: int, skew: float, kurtosis: float) -> float:
    """Bailey and Lopez de Prado, SSRN 2460551, written out for one case."""
    width = 1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe * sharpe
    dispersion = width / (sample_length - 1)
    benchmark = math.sqrt(dispersion) * (
        (1.0 - EULER) * NORMAL.inv_cdf(1.0 - 1.0 / n_trials)
        + EULER * NORMAL.inv_cdf(1.0 - math.exp(-1.0) / n_trials)
    )
    statistic = (sharpe - benchmark) * math.sqrt(sample_length - 1) / math.sqrt(width)
    return NORMAL.cdf(statistic)


def test_deflated_sharpe_matches_the_published_formula() -> None:
    got = deflated_sharpe(1.5, n_trials=10, sample_length=40, skew=0.0, kurtosis=3.0)
    expect = _by_hand(1.5, 10, 40, 0.0, 3.0)
    assert got is not None
    assert abs(got - expect) < 1e-12
    # A second hand value, rounded from the same formula: N=2, T=20, SR=1, skew 0, kurtosis 3.
    assert abs(deflated_sharpe(1.0, n_trials=2, sample_length=20, skew=0.0, kurtosis=3.0) - _by_hand(1.0, 2, 20, 0.0, 3.0)) < 1e-12


def test_more_trials_lower_the_deflated_sharpe() -> None:
    few = deflated_sharpe(1.0, n_trials=2, sample_length=50, skew=0.0, kurtosis=3.0)
    many = deflated_sharpe(1.0, n_trials=30, sample_length=50, skew=0.0, kurtosis=3.0)
    assert few is not None and many is not None
    assert many < few


def test_too_few_observations_are_not_a_sharpe() -> None:
    assert sharpe_ratio((1.0,)) is None
    assert deflated_sharpe(1.0, n_trials=0, sample_length=10, skew=0.0, kurtosis=3.0) is None


def test_moments_of_a_symmetric_sample() -> None:
    values = tuple(float(item) for item in (-2, -1, 0, 1, 2))
    assert abs(sample_skew(values)) < 1e-12
    assert sample_kurtosis(values) > 0


def test_probability_of_overfitting_is_zero_when_the_winner_wins_everywhere() -> None:
    rows = []
    for trial in range(4):
        rows.append(tuple(float(trial + 1) + (0.1 if index % 2 == 0 else -0.05) for index in range(16)))
    assert probability_of_overfitting(tuple(rows)) == 0.0


def test_probability_of_overfitting_rises_when_the_in_sample_winner_fails_out_of_sample() -> None:
    # Trial 0 is best on the first half and worst on the second half.
    rows = []
    for trial in range(4):
        first = tuple(float(10 - trial) + (0.1 if index % 2 == 0 else -0.05) for index in range(8))
        second = tuple(float(trial) + (0.1 if index % 2 == 0 else -0.05) for index in range(8))
        rows.append(first + second)
    got = probability_of_overfitting(tuple(rows))
    assert got is not None and got > 0.0


def test_net_selection_pbo_includes_the_last_observation_and_preserves_one_rao():
    base = 10**64
    stable = tuple(tuple(base + trial for _ in range(16)) for trial in range(4))
    assert probability_of_overfitting(stable, metric="net_pnl") == 0
    flipped = tuple(row + (base - 1000 * trial,) for trial, row in enumerate(stable))
    assert probability_of_overfitting(flipped, metric="net_pnl") == 1
