"""Pearson and Spearman correlation of aligned returns. Prices are not the input."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import MarketRegime, SubnetCorrelation

CORRELATION_VERSION = "btas-correlation-v1"
REGIME_VERSION = "btas-regime-v1"


@dataclass(frozen=True)
class ReturnPoint:
    block_number: int
    value: Decimal | None


def aligned(left: list[ReturnPoint], right: list[ReturnPoint], as_of_block: int) -> list[tuple[Decimal, Decimal]]:
    """Pairs that share a block at or before `as_of_block`. A missing side is dropped."""
    right_by_block = {point.block_number: point.value for point in right if point.block_number <= as_of_block}
    pairs: list[tuple[Decimal, Decimal]] = []
    for point in left:
        if point.block_number > as_of_block or point.value is None:
            continue
        other = right_by_block.get(point.block_number)
        if other is None:
            continue
        pairs.append((point.value, other))
    return pairs


def pearson(pairs: list[tuple[Decimal, Decimal]], min_observations: int | None) -> Decimal | None:
    return _correlate(pairs, min_observations, ranked=False)


def spearman(pairs: list[tuple[Decimal, Decimal]], min_observations: int | None) -> Decimal | None:
    return _correlate(pairs, min_observations, ranked=True)


def correlation_row(
    lifecycle_a: int,
    lifecycle_b: int,
    pairs: list[tuple[Decimal, Decimal]],
    *,
    method: str,
    basis: str,
    window: str,
    as_of_block: int,
    min_observations: int | None,
) -> SubnetCorrelation:
    if lifecycle_a > lifecycle_b:
        lifecycle_a, lifecycle_b = lifecycle_b, lifecycle_a
        pairs = [(right, left) for left, right in pairs]
    coefficient = pearson(pairs, min_observations) if method == "pearson" else spearman(pairs, min_observations)
    return SubnetCorrelation(
        lifecycle_a=lifecycle_a,
        lifecycle_b=lifecycle_b,
        basis=basis,
        window=window,
        as_of_block=as_of_block,
        method=method,
        observations=len(pairs),
        coefficient=coefficient,
        model_version=CORRELATION_VERSION,
    )


def regime_row(scope: str, lifecycle_id: int | None, as_of_block: int) -> MarketRegime:
    """No numeric regime rule is configured, so the label is uncertain and names that fact."""
    return MarketRegime(
        scope=scope,
        lifecycle_id=lifecycle_id,
        as_of_block=as_of_block,
        model_version=REGIME_VERSION,
        label="uncertain",
        evidence={"rule": "none_configured"},
        confidence=None,
    )


def store_correlation(session: Session, row: SubnetCorrelation) -> None:
    key = (row.lifecycle_a, row.lifecycle_b, row.basis, row.window, row.as_of_block, row.method)
    current = session.get(SubnetCorrelation, key)
    if current is None:
        session.add(row)
        return
    current.observations = row.observations
    current.coefficient = row.coefficient
    current.model_version = row.model_version


def store_regime(session: Session, row: MarketRegime) -> None:
    session.add(row)


def _correlate(
    pairs: list[tuple[Decimal, Decimal]],
    min_observations: int | None,
    *,
    ranked: bool,
) -> Decimal | None:
    if min_observations is None or len(pairs) < max(min_observations, 2):
        return None
    left = [pair[0] for pair in pairs]
    right = [pair[1] for pair in pairs]
    if ranked:
        left = _ranks(left)
        right = _ranks(right)
    return _pearson(left, right)


def _pearson(left: list[Decimal], right: list[Decimal]) -> Decimal | None:
    count = Decimal(len(left))
    mean_left = sum(left, Decimal(0)) / count
    mean_right = sum(right, Decimal(0)) / count
    product = sum((x - mean_left) * (y - mean_right) for x, y in zip(left, right))
    left_square = sum((x - mean_left) ** 2 for x in left)
    right_square = sum((y - mean_right) ** 2 for y in right)
    if left_square == 0 or right_square == 0:
        return None
    scale = _sqrt(left_square * right_square)
    if scale == 0:
        return None
    return product / scale


def _ranks(values: list[Decimal]) -> list[Decimal]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [Decimal(0)] * len(values)
    start = 0
    while start < len(order):
        stop = start
        while stop + 1 < len(order) and values[order[stop + 1]] == values[order[start]]:
            stop += 1
        average = Decimal(start + 1 + stop + 1) / 2
        for index in range(start, stop + 1):
            ranks[order[index]] = average
        start = stop + 1
    return ranks


def _sqrt(value: Decimal) -> Decimal:
    whole = value.to_integral_value()
    if whole == value and whole >= 0:
        root = math.isqrt(int(whole))
        if Decimal(root) * Decimal(root) == whole:
            return Decimal(root)
    guess = Decimal(math.sqrt(float(value)))
    return (guess + value / guess) / 2
