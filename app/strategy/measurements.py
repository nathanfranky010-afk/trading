"""Pinned measurements for rotation, fusion, and relative value.

Formulas use stored rows only. A missing input stays missing. Nothing here
changes a strategy threshold. execution_enabled stays false.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_DOWN

from app.analytics.indicators.formulas import VERSION as INDICATOR_VERSION
from app.strategy.contracts import PriceLeg

RAO_PER_TAO = 1_000_000_000
ROTATION_VERSION = "rotation-inputs-v1"
RSI_LENGTH = 14
RSI_PARAMETERS = json.dumps(
    {"length": RSI_LENGTH, "version": INDICATOR_VERSION},
    sort_keys=True,
    separators=(",", ":"),
)


@dataclass(frozen=True)
class StoredQuote:
    block_number: int
    direction: str
    size_rao: int
    output_rao: int | None
    slippage_rao: int | None
    price_impact: Decimal | None
    stale: bool


def reference_size_rao(size_tao: Decimal) -> int | None:
    """Whole rao for the configured reference size. A fraction of a rao stays missing."""
    scaled = size_tao * Decimal(RAO_PER_TAO)
    if scaled <= 0 or scaled != scaled.to_integral_value():
        return None
    return int(scaled)


def advantage_from_score(score: Decimal | None, size_rao: int | None) -> int | None:
    """Floor of `score / 100 * reference size` in rao.

    The stored opportunity score is 0–100. The rotation gate compares advantage
    with costs in rao, so the score is placed on the reference notional. A
    missing score stays missing. A stored score of 0 is 0 rao.
    """
    if score is None or size_rao is None or score < 0 or score > 100:
        return None
    raw = (score * Decimal(size_rao)) / Decimal(100)
    return int(raw.to_integral_value(rounding=ROUND_DOWN))


def rotation_inputs(
    quotes: tuple[StoredQuote, ...],
    *,
    block: int,
    reference_rao: int | None,
    score: Decimal | None,
) -> tuple[int | None, int | None, int | None, Decimal | None]:
    """Entry slippage, exit slippage, score notional, and the entry price impact.

    The fee inside a quote is not added. A later block is ignored. A missing
    quote, slippage, score, or impact stays None.
    """
    buy = _quote(quotes, block, "tao_to_alpha", reference_rao)
    entry = None if buy is None else buy.slippage_rao
    exit_size = None if buy is None else buy.output_rao
    sell = _quote(quotes, block, "alpha_to_tao", exit_size)
    exit_cost = None if sell is None else sell.slippage_rao
    advantage = advantage_from_score(score, reference_rao)
    penalty = None if buy is None or buy.price_impact is None or buy.price_impact < 0 else buy.price_impact
    return entry, exit_cost, advantage, penalty


def _quote(
    quotes: tuple[StoredQuote, ...],
    block: int,
    direction: str,
    size: int | None,
) -> StoredQuote | None:
    if size is None:
        return None
    chosen: StoredQuote | None = None
    for quote in quotes:
        if quote.stale or quote.direction != direction or quote.size_rao != size or quote.block_number > block:
            continue
        if chosen is None or quote.block_number >= chosen.block_number:
            chosen = quote
    return chosen


def technical_factor(value: Decimal | None) -> Decimal | None:
    """Stored RSI is already 0–100. A gap, or a value outside that scale, stays missing."""
    if value is None or value < 0 or value > 100:
        return None
    return value


def split_prices(
    series: tuple[tuple[datetime, int | None], ...],
    lifecycle_id: int,
    training_bars: int,
    eval_bars: int,
) -> tuple[PriceLeg, PriceLeg] | None:
    """Older closes are training. The newer closes are the eval window. They do not overlap."""
    need = training_bars + eval_bars
    if training_bars < 1 or eval_bars < 1 or len(series) < need:
        return None
    window = series[-need:]
    train = window[:training_bars]
    evaluation = window[training_bars:]
    return _leg(lifecycle_id, train), _leg(lifecycle_id, evaluation)


def shared_closes(
    left: dict[datetime, int | None],
    right: dict[datetime, int | None],
    *,
    as_of: datetime,
    bar_seconds: int = 300,
) -> tuple[tuple[datetime, int | None], tuple[datetime, int | None]]:
    """Bucket starts both sides have finished. A missing close stays None. No later bucket is included."""
    width = timedelta(seconds=bar_seconds)
    starts = tuple(sorted(start for start in left.keys() & right.keys() if start + width <= as_of))
    return tuple((start, left[start]) for start in starts), tuple((start, right[start]) for start in starts)


def derived_pairs(
    rows: tuple[tuple[int, int, int, Decimal | None, int | None], ...],
    *,
    block: int,
    minimum: Decimal,
    min_observations: int,
    limit: int,
) -> tuple[tuple[int, int], ...]:
    """Latest stored Pearson pair at or before the pin, when the coefficient and the count clear the floors."""
    latest: dict[tuple[int, int], tuple[int, Decimal, int]] = {}
    for left, right, row_block, coefficient, observations in rows:
        if row_block > block or coefficient is None or observations is None:
            continue
        if observations < min_observations or abs(coefficient) < minimum:
            continue
        key = (left, right) if left < right else (right, left)
        seen = latest.get(key)
        if seen is None or row_block >= seen[0]:
            latest[key] = (row_block, coefficient, observations)
    ordered = sorted(latest, key=lambda key: (-abs(latest[key][1]), key[0], key[1]))
    return tuple(ordered[:limit])


def _leg(lifecycle_id: int, points: tuple[tuple[datetime, int | None], ...]) -> PriceLeg:
    return PriceLeg(
        lifecycle_id=lifecycle_id,
        prices_rao=tuple(price for _, price in points),
        timestamps=tuple(moment for moment, _ in points),
        short_available=False,
    )
