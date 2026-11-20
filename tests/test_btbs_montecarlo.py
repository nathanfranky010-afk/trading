"""The reshuffle figures match a hand-run path. The same seed repeats."""

import random
from decimal import Decimal

from app.backtesting.montecarlo import resample, sample_drawdown, stress_cost, stress_liquidity, summarize

PNLS = (100, -60, 100, -90)


def test_one_path_matches_the_hand_calculation() -> None:
    report = summarize(50, (PNLS, (-60, -90, 100, 100)))
    assert report.drawdowns_tao_rao == (90, 150)
    assert report.ruin_count == 1
    assert report.endings_tao_rao == (100, 100)
    assert report.returns == (Decimal(1), Decimal(1))
    assert report.note.startswith("These figures describe a seeded reshuffle")
    assert sample_drawdown(report.drawdowns_tao_rao, 0) == 90
    assert sample_drawdown(report.drawdowns_tao_rao, 100) == 150
    assert sample_drawdown((), 50) is None


def test_the_same_seed_repeats_and_a_missing_stress_stays_empty() -> None:
    first = resample(PNLS, method="shuffle", draws=6, seed=5)
    second = resample(PNLS, method="shuffle", draws=6, seed=5)
    assert first == second
    probe = random.Random(5)
    order = list(PNLS)
    probe.shuffle(order)
    assert first[0] == tuple(order)
    blocks = resample(PNLS, method="block", draws=3, seed=5, block_length=2)
    assert all(len(path) == len(PNLS) for path in blocks)
    assert stress_cost(10, (5, 5), None) is None
    assert stress_cost(10, (5, 5), 1) == 18
    assert stress_liquidity(10, ((40, 5),), None) is None
    assert stress_liquidity(10, ((40, 5),), 0) is None
    assert stress_liquidity(10, ((40, 5),), 40) == 15
