"""Runtime liquidity quotes. The local balancer equation is not the stored price."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import LiquidityEstimate
from app.database.models.base import whole_rao

MODEL_VERSION = "btas-liquidity-v1"


@dataclass(frozen=True)
class RuntimeQuote:
    """Integers returned by sim_swap_tao_for_alpha or sim_swap_alpha_for_tao."""

    output_rao: int
    fee_rao: int
    tao_slippage_rao: int | None


def observed_impact(value: object) -> Decimal | None:
    if type(value) is int:
        value = Decimal(value)
    return value if isinstance(value, Decimal) and value.is_finite() and value >= 0 else None


def usable_output(quote: LiquidityEstimate | None, *, require_fee: bool = True) -> int | None:
    """Net output as observed, never a rounded value or gross minus the fee again."""
    if quote is None or quote.stale is not False or not whole_rao(quote.size_rao):
        return None
    if (require_fee or quote.fee_rao is not None) and whole_rao(quote.fee_rao) is None:
        return None
    if quote.slippage_rao is not None and whole_rao(quote.slippage_rao) is None:
        return None
    if quote.price_impact is not None and observed_impact(quote.price_impact) is None:
        return None
    return whole_rao(quote.output_rao)


def price_impact(tao_slippage_rao: int | None, size_rao: int) -> Decimal | None:
    """quote.tao_slippage / Q. NULL when the runtime omitted slippage or Q is zero."""
    if tao_slippage_rao is None or size_rao == 0:
        return None
    return Decimal(tao_slippage_rao) / Decimal(size_rao)


def estimate_rows(
    lifecycle_id: int,
    block_number: int,
    quotes: dict[tuple[str, int], RuntimeQuote | None],
    *,
    market_kind: str,
    reserve_rao: int | None = None,
    thin_reserve_rao: int | None = None,
    snapshot_time: datetime | None = None,
    quoted_at: datetime | None = None,
    freshness: timedelta | None = None,
) -> list[LiquidityEstimate]:
    """One row per returned runtime quote. Root, an empty size list, and a failed quote add none."""
    if market_kind != "alpha_amm" or not quotes:
        return []
    stale = _stale(snapshot_time, quoted_at, freshness)
    thin = thin_reserve_rao is not None and (reserve_rao is None or reserve_rao < thin_reserve_rao)
    rows: list[LiquidityEstimate] = []
    for (direction, size_rao), quote in quotes.items():
        if quote is None:
            continue
        rows.append(
            LiquidityEstimate(
                lifecycle_id=lifecycle_id,
                block_number=block_number,
                direction=direction,
                size_rao=Decimal(size_rao),
                model_version=MODEL_VERSION,
                output_rao=Decimal(quote.output_rao),
                fee_rao=Decimal(quote.fee_rao),
                slippage_rao=None if quote.tao_slippage_rao is None else Decimal(quote.tao_slippage_rao),
                price_impact=None if thin else price_impact(quote.tao_slippage_rao, size_rao),
                round_trip_cost=None,
                quoted_at=quoted_at,
                stale=stale,
            )
        )
    return rows


def store_estimates(session: Session, rows: list[LiquidityEstimate]) -> None:
    for row in rows:
        key = (row.lifecycle_id, row.block_number, row.direction, row.size_rao, row.model_version)
        current = session.get(LiquidityEstimate, key)
        if current is None:
            session.add(row)
            continue
        for name in (
            "output_rao",
            "fee_rao",
            "slippage_rao",
            "price_impact",
            "round_trip_cost",
            "quoted_at",
            "stale",
        ):
            setattr(current, name, getattr(row, name))


def _stale(snapshot_time: datetime | None, quoted_at: datetime | None, freshness: timedelta | None) -> bool:
    if freshness is None or snapshot_time is None or quoted_at is None:
        return False
    return quoted_at - snapshot_time > freshness
