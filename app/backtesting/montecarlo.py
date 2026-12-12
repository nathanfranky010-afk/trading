"""Seeded reshuffles of a supplied trade sample. The figures describe that reshuffle."""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

from app.core.errors import ConfigError

SAMPLE_NOTE = (
    "These figures describe a seeded reshuffle of the supplied trades. "
    "Reordering drops the dependence that comes from sharing one pool."
)


@dataclass(frozen=True)
class Distribution:
    drawdowns_tao_rao: tuple[int, ...]
    returns: tuple[Decimal | None, ...]
    endings_tao_rao: tuple[int | None, ...]
    ruin_count: int
    note: str


def resample(
    pnls_tao_rao: tuple[int, ...],
    *,
    method: str,
    draws: int,
    seed: int,
    block_length: int | None = None,
) -> tuple[tuple[int, ...], ...]:
    """Shuffle trade order, or draw contiguous blocks, with replacement."""
    if draws <= 0:
        raise ConfigError("draws must be positive")
    if method not in {"shuffle", "block"}:
        raise ConfigError("unknown resample method")
    rng = random.Random(seed)
    if method == "shuffle":
        paths: list[tuple[int, ...]] = []
        for _ in range(draws):
            order = list(pnls_tao_rao)
            rng.shuffle(order)
            paths.append(tuple(order))
        return tuple(paths)
    return tuple(block_paths(pnls_tao_rao, draws=draws, seed=seed, block_length=block_length))


def block_paths(values: tuple[int, ...], *, draws: int, seed: int, block_length: int | None) -> Iterator[tuple[int, ...]]:
    """Yield seeded moving-block samples without materializing all draws in memory."""
    if draws <= 0:
        raise ConfigError("draws must be positive")
    if block_length is None or block_length <= 0 or block_length > len(values):
        raise ConfigError("block length is outside the sample")
    width = len(values)
    starts = range(width - block_length + 1)
    rng = random.Random(seed)
    for _ in range(draws):
        path: list[int] = []
        while len(path) < width:
            start = rng.choice(starts)
            path.extend(values[start : start + block_length])
        yield tuple(path[:width])


def summarize(initial_tao_rao: int, paths: tuple[tuple[int, ...], ...]) -> Distribution:
    drawdowns: list[int] = []
    returns: list[Decimal | None] = []
    endings: list[int | None] = []
    ruins = 0
    for path in paths:
        drawdown, ending, ruined = _path(initial_tao_rao, path)
        drawdowns.append(drawdown)
        endings.append(ending)
        returns.append(None if initial_tao_rao <= 0 else Decimal(ending - initial_tao_rao) / Decimal(initial_tao_rao))
        ruins += 1 if ruined else 0
    return Distribution(tuple(drawdowns), tuple(returns), tuple(endings), ruins, SAMPLE_NOTE)


def sample_drawdown(drawdowns_tao_rao: tuple[int, ...], percent: int) -> int | None:
    """An order statistic of this reshuffle. It is a description of the sample."""
    if not drawdowns_tao_rao or percent < 0 or percent > 100:
        return None
    ordered = sorted(drawdowns_tao_rao)
    index = (percent * (len(ordered) - 1)) // 100
    return ordered[index]


def stress_cost(initial_tao_rao: int, pnls_tao_rao: tuple[int, ...], extra_fee_tao_rao: int | None) -> int | None:
    """Subtract a supplied TAO fee from each trade. A missing fee stays empty."""
    if extra_fee_tao_rao is None:
        return None
    if extra_fee_tao_rao < 0:
        raise ConfigError("negative_amount")
    ending = initial_tao_rao
    for pnl in pnls_tao_rao:
        ending += pnl - extra_fee_tao_rao
    return ending


def stress_liquidity(
    initial_tao_rao: int,
    trades: tuple[tuple[int, int], ...],
    reserve_tao_rao: int | None,
) -> int | None:
    """Keep the supplied P&L when every notional fits in the reserve. Otherwise leave the ending empty."""
    if reserve_tao_rao is None:
        return None
    ending = initial_tao_rao
    for notional, pnl in trades:
        if notional > reserve_tao_rao:
            return None
        ending += pnl
    return ending


def _path(initial: int, pnls: tuple[int, ...]) -> tuple[int, int, bool]:
    equity = initial
    peak = initial
    worst = 0
    ruined = equity <= 0
    for pnl in pnls:
        equity += pnl
        if equity > peak:
            peak = equity
        worst = max(worst, peak - equity)
        ruined = ruined or equity <= 0
    return worst, equity, ruined
