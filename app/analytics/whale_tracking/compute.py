"""Large public stake events. Percentile and price-impact rules are not applied."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.analytics.capital_flows.compute import ClassifiedStake
from app.database.models.base import RAO_PER_TAO

DETECTOR = "public_size"


@dataclass(frozen=True)
class WhaleHit:
    lifecycle_id: int
    block_number: int
    event_index: int
    event_type: str
    tao_rao: int
    threshold_name: str
    threshold_value: Decimal
    reason: str


def whale_hits(
    events: tuple[ClassifiedStake, ...],
    *,
    absolute_tao: Decimal,
    reserve_fraction: Decimal | None = None,
    reserves_rao: dict[int, int] | None = None,
) -> list[WhaleHit]:
    """Flag buys, sells, and transfers that meet an approved size rule."""
    absolute_rao = int(absolute_tao * RAO_PER_TAO)
    hits: list[WhaleHit] = []
    for event in events:
        if event.tx_type not in {"alpha_buy", "alpha_sell", "stake_transfer"}:
            continue
        tao = event.tao_gross_rao or 0
        if tao >= absolute_rao:
            hits.append(
                WhaleHit(
                    event.lifecycle_id,
                    event.block_number,
                    event.event_index,
                    _event_type(event.tx_type),
                    tao,
                    "absolute_tao",
                    Decimal(absolute_rao),
                    event.tx_type,
                )
            )
        reserve = None if reserves_rao is None else reserves_rao.get(event.lifecycle_id)
        if reserve_fraction is not None and reserve not in (None, 0) and Decimal(tao) / Decimal(reserve) >= reserve_fraction:
            hits.append(
                WhaleHit(
                    event.lifecycle_id,
                    event.block_number,
                    event.event_index,
                    _event_type(event.tx_type),
                    tao,
                    "reserve_fraction",
                    reserve_fraction,
                    event.tx_type,
                )
            )
    return hits


def _event_type(tx_type: str) -> str:
    if tx_type == "alpha_buy":
        return "large_buy"
    if tx_type == "alpha_sell":
        return "large_sell"
    return "large_transfer"
