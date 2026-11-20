"""Correlations of aligned returns and deterministic regime labels. Prices are not the correlation input.

`btas-correlation-v2` and `btas-regime-v2`, METHODS_PROPOSAL.md sections 4 and 5.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import RegimeSettings
from app.database.models import MarketRegime, SubnetCorrelation

CORRELATION_VERSION = "btas-correlation-v2"
REGIME_VERSION = "btas-regime-v2"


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


def bucket_pairs(
    left: dict[datetime, Decimal | None], right: dict[datetime, Decimal | None]
) -> list[tuple[Decimal, Decimal]]:
    """Returns that share a bucket start, oldest first. A NULL on either side drops the bucket."""
    pairs = []
    for bucket in sorted(left.keys() & right.keys()):
        x, y = left[bucket], right[bucket]
        if x is not None and y is not None:
            pairs.append((x, y))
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
    min_active: int = 0,
    context: dict | None = None,
) -> SubnetCorrelation:
    """One canonical row (`lifecycle_a < lifecycle_b`). The evidence names the gate that withheld a coefficient."""
    if lifecycle_a > lifecycle_b:
        lifecycle_a, lifecycle_b = lifecycle_b, lifecycle_a
        pairs = [(right, left) for left, right in pairs]
    active_a = sum(1 for left, _ in pairs if left != 0)
    active_b = sum(1 for _, right in pairs if right != 0)
    if min_observations is None or len(pairs) < max(min_observations, 2):
        coefficient, reason = None, "below_min_observations"
    elif active_a < min_active or active_b < min_active:
        coefficient, reason = None, "inactive_price"
    else:
        coefficient = pearson(pairs, min_observations) if method == "pearson" else spearman(pairs, min_observations)
        reason = None if coefficient is not None else "zero_variance"
    evidence = {
        "active_a": active_a,
        "active_b": active_b,
        "min_observations": min_observations,
        "min_active": min_active,
        "reason": reason,
        **(context or {}),
    }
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
        evidence=evidence,
    )


def log_return(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    """`ln(current / previous)`. NULL when either side is missing or not positive."""
    if current is None or previous is None or current <= 0 or previous <= 0:
        return None
    return (Decimal(current) / Decimal(previous)).ln()


@dataclass(frozen=True)
class RegimeStats:
    expected: int
    observed: int
    active: int
    total: Decimal
    sigma: Decimal | None
    t: Decimal | None


def regime_stats(returns: list[Decimal | None], expected: int) -> RegimeStats:
    """G = sum of observed log returns, sigma = population std, t = G / (sigma * sqrt(k)) over k observed returns."""
    observed = [value for value in returns if value is not None]
    count = len(observed)
    active = sum(1 for value in observed if value != 0)
    if count == 0:
        return RegimeStats(expected, 0, 0, Decimal(0), None, None)
    total = sum(observed, Decimal(0))
    mean = total / Decimal(count)
    sigma = (sum((value - mean) ** 2 for value in observed) / Decimal(count)).sqrt()
    t = None if sigma == 0 else total / (sigma * Decimal(count).sqrt())
    return RegimeStats(expected, count, active, total, sigma, t)


def baseline_sigma(windows: list[list[Decimal | None]], expected: int, settings: RegimeSettings) -> Decimal | None:
    """Median sigma of earlier windows. Every one of them must pass the coverage and activity rules."""
    sigmas = []
    for returns in windows:
        stats = regime_stats(returns, expected)
        if not _covered(stats, settings) or stats.active < settings.min_active_returns or not stats.sigma:
            return None
        sigmas.append(stats.sigma)
    if len(sigmas) < settings.vol_baseline_windows:
        return None
    ordered = sorted(sigmas)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def classify(
    stats: RegimeStats,
    *,
    sigma_base: Decimal | None,
    settings: RegimeSettings,
    stale: bool = False,
    seen: bool = True,
    coverage_reason: str = "insufficient_history",
) -> tuple[str, str | None, dict]:
    """First matching rule wins: data checks, strong trend, high volatility, flat, then ambiguous."""
    ratio = None if sigma_base is None or sigma_base == 0 or stats.sigma is None else stats.sigma / sigma_base
    volatility = None if ratio is None else ("high" if ratio >= settings.vol_high_ratio else "normal")
    if not seen or not _covered(stats, settings):
        rule, label, reason = 1, "uncertain", coverage_reason
    elif stale:
        rule, label, reason = 1, "uncertain", "stale_spot"
    elif stats.active < settings.min_active_returns or stats.t is None:
        rule, label, reason = 2, "uncertain", "inactive_price"
    elif stats.t >= settings.t_trend:
        rule, label, reason = 3, "bullish", "trend"
    elif stats.t <= -settings.t_trend:
        rule, label, reason = 4, "bearish", "trend"
    elif volatility == "high":
        rule, label, reason = 5, "high_volatility", "volatility"
    elif abs(stats.t) < settings.t_flat:
        rule, label, reason = 6, "sideways", "flat"
    else:
        rule, label, reason = 7, "uncertain", "ambiguous_trend"
    evidence = {
        "rule": rule,
        "reason": reason,
        "expected": stats.expected,
        "observed": stats.observed,
        "active": stats.active,
        "total_log_return": _text(stats.total),
        "sigma": _text(stats.sigma),
        "t": _text(stats.t),
        "sigma_base": _text(sigma_base),
        "volatility_ratio": _text(ratio),
        "parameters": {
            "lookback": settings.lookback,
            "min_coverage": str(settings.min_coverage),
            "min_active_returns": settings.min_active_returns,
            "t_trend": str(settings.t_trend),
            "t_flat": str(settings.t_flat),
            "vol_baseline_windows": settings.vol_baseline_windows,
            "vol_high_ratio": str(settings.vol_high_ratio),
        },
    }
    return label, (volatility if rule > 2 else None), evidence


def index_returns(series: dict[int, list[Decimal]], weights: dict[int, Decimal]) -> list[Decimal]:
    """`m_t = sum_i w_i * g_it` with `w_i = R_i / sum R_j`. Every series must be complete and the same length."""
    total = sum(weights.values(), Decimal(0))
    if total <= 0 or not series:
        return []
    length = len(next(iter(series.values())))
    return [sum((weights[key] / total) * values[index] for key, values in series.items()) for index in range(length)]


def regime_row(
    scope: str,
    lifecycle_id: int | None,
    as_of_block: int,
    *,
    label: str,
    volatility_label: str | None,
    evidence: dict,
) -> MarketRegime:
    return MarketRegime(
        scope=scope,
        lifecycle_id=lifecycle_id,
        as_of_block=as_of_block,
        model_version=REGIME_VERSION,
        label=label,
        volatility_label=volatility_label,
        evidence=evidence,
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
    current.evidence = row.evidence


def store_regime(session: Session, row: MarketRegime) -> bool:
    """Insert unless a row with the same scope, lifecycle, block, and version exists."""
    query = select(MarketRegime.id).where(
        MarketRegime.scope == row.scope,
        MarketRegime.as_of_block == row.as_of_block,
        MarketRegime.model_version == row.model_version,
    )
    query = query.where(
        MarketRegime.lifecycle_id.is_(None) if row.lifecycle_id is None else MarketRegime.lifecycle_id == row.lifecycle_id
    )
    if session.scalars(query).first() is not None:
        return False
    session.add(row)
    return True


def _covered(stats: RegimeStats, settings: RegimeSettings) -> bool:
    return Decimal(stats.observed) >= settings.min_coverage * Decimal(stats.expected)


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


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
