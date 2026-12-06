"""Dated claims from outside sources. The shortlist does not use them by default.

Reading is manual. This module does not post to X and does not change
execution_enabled.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

EXCLUDED_HANDLES = frozenset({"whalenewsdaily"})
MIN_RESOLVED = 20
HIT_RATE_MIN = Decimal("0.55")
DIRECTIONS = frozenset({"up", "down", "flat"})


def normalize_handle(handle: str) -> str:
    return handle.strip().lstrip("@").lower()


def window_return(prices: tuple[int, ...]) -> Decimal | None:
    """Return from the first price to the last. The second print is not the end."""
    if len(prices) < 2 or prices[0] <= 0:
        return None
    return (Decimal(prices[-1]) - Decimal(prices[0])) / Decimal(prices[0])


def emission_yield(tao_in_emission_rao: int | None, price_rao: int | None) -> str | None:
    """tao_in_emission / price. None when either input was not observed."""
    if tao_in_emission_rao is None or price_rao is None or price_rao <= 0:
        return None
    return format(Decimal(tao_in_emission_rao) / Decimal(price_rao), "f")


@dataclass(frozen=True)
class OutsideSignal:
    source_handle: str
    claim: str
    asset: str
    direction: str
    horizon_blocks: int
    as_of: datetime
    later_return_rao: int | None = None
    outcome: str | None = None

    @property
    def excluded(self) -> bool:
        return normalize_handle(self.source_handle) in EXCLUDED_HANDLES


def record_signal(
    *,
    source_handle: str,
    claim: str,
    asset: str,
    direction: str,
    horizon_blocks: int,
    as_of: datetime,
) -> OutsideSignal:
    if direction not in DIRECTIONS:
        raise ValueError("direction must be up, down, or flat")
    if horizon_blocks <= 0:
        raise ValueError("horizon_blocks must be positive")
    if not claim.strip() or not asset.strip():
        raise ValueError("claim and asset are required")
    return OutsideSignal(source_handle, claim.strip(), asset.strip(), direction, horizon_blocks, as_of)


def score_signal(signal: OutsideSignal, later_return_rao: int | None) -> OutsideSignal:
    """Hit or miss from the later return. None stays unresolved."""
    if later_return_rao is None:
        return OutsideSignal(
            signal.source_handle,
            signal.claim,
            signal.asset,
            signal.direction,
            signal.horizon_blocks,
            signal.as_of,
            None,
            None,
        )
    if signal.direction == "up":
        outcome = "hit" if later_return_rao > 0 else "miss"
    elif signal.direction == "down":
        outcome = "hit" if later_return_rao < 0 else "miss"
    else:
        outcome = "hit" if later_return_rao == 0 else "miss"
    return OutsideSignal(
        signal.source_handle,
        signal.claim,
        signal.asset,
        signal.direction,
        signal.horizon_blocks,
        signal.as_of,
        later_return_rao,
        outcome,
    )


def source_passed(handle: str, outcomes: tuple[str, ...]) -> bool:
    """True only after the pre-registered hit-rate test. Excluded handles never pass."""
    if normalize_handle(handle) in EXCLUDED_HANDLES:
        return False
    resolved = tuple(item for item in outcomes if item in {"hit", "miss"})
    if len(resolved) < MIN_RESOLVED:
        return False
    hits = sum(1 for item in resolved if item == "hit")
    return Decimal(hits) / Decimal(len(resolved)) >= HIT_RATE_MIN


def shortlist_uses_source(handle: str, outcomes: tuple[str, ...]) -> bool:
    """The shortlist may consult a source only after source_passed."""
    return source_passed(handle, outcomes)
