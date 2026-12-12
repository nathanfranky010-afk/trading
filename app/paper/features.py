"""Paper inputs from stored rows at one block. A missing observation stays missing.

Return is `(P_t - P_{t-1}) / P_{t-1}` for adjacent stored blocks. Volatility is the
sample standard deviation of those returns, divisor `n - 1`. It is not annualized.
The policy drawdown is peak equity minus equity, in rao. A reserve is not a price.
Regime labels are the stored `btas-regime-v2` rows. This module does not write them.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.analytics.correlation import REGIME_VERSION, ReturnPoint, aligned, pearson
from app.backtesting.metrics import _volatility
from app.database.models import MarketRegime, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.base import whole_rao
from app.processing.anomalies import percent_change


@dataclass(frozen=True)
class SpotFeatures:
    spot_rao: int | None
    reserve_tao_rao: int | None
    returns: tuple[Decimal, ...] | None
    volatility: Decimal | None
    drawdown_rao: int | None


def observed_spots(
    session: Session, lifecycles: set[int], block: int, max_age: int,
) -> dict[int, tuple[int, int | None]]:
    """Latest pool observation within the age limit, in the lifecycle held at the pin."""
    if not lifecycles:
        return {}
    pool = SubnetPoolSnapshot
    life = SubnetLifecycle
    rows = session.execute(
        select(pool.lifecycle_id, pool.block_number, pool.spot_price_rao).join(life, life.id == pool.lifecycle_id)
        .where(pool.lifecycle_id.in_(lifecycles), pool.block_number.between(max(0, block - max_age), block),
               life.first_seen_block <= pool.block_number, life.registered_at_block <= pool.block_number,
               or_(life.ended_block.is_(None), life.ended_block > block))
        .distinct(pool.lifecycle_id).order_by(pool.lifecycle_id, pool.block_number.desc())
    )
    # Don't replace an invalid latest observation with a favorable older price.
    return {key: (height, whole_rao(price) or None) for key, height, price in rows}


def spot_features(
    session: Session,
    lifecycle_id: int,
    as_of_block: int,
    *,
    equity_rao: int | None = None,
    peak_equity_rao: int | None = None,
) -> SpotFeatures:
    """Read spots at or before `as_of_block`. A later row is not visible."""
    rows = session.scalars(
        select(SubnetPoolSnapshot)
        .where(
            SubnetPoolSnapshot.lifecycle_id == lifecycle_id,
            SubnetPoolSnapshot.block_number <= as_of_block,
        )
        .order_by(SubnetPoolSnapshot.block_number)
    ).all()
    spot = _latest_spot(rows)
    reserve = _reserve_at(rows, as_of_block)
    returns = returns_from_spots(_spot_pairs(rows))
    return SpotFeatures(spot, reserve, returns, _volatility(returns), observed_drawdown(equity_rao, peak_equity_rao))


def observed_drawdown(equity_rao: int | None, peak_equity_rao: int | None) -> int | None:
    """Peak minus equity, in rao. A missing side stays missing."""
    if equity_rao is None or peak_equity_rao is None or equity_rao > peak_equity_rao:
        return None
    return peak_equity_rao - equity_rao


def paired_pearson(
    left: list[ReturnPoint],
    right: list[ReturnPoint],
    as_of_block: int,
    min_observations: int,
) -> Decimal | None:
    """Pearson on pairs at or before `as_of_block`. A short or zero-variance window is missing."""
    return pearson(aligned(left, right, as_of_block), min_observations)


def regime_label(session: Session, lifecycle_id: int, as_of_block: int) -> str | None:
    """The latest stored regime at or before the block. A later label is not used."""
    row = session.scalars(
        select(MarketRegime)
        .where(
            MarketRegime.scope == "subnet",
            MarketRegime.lifecycle_id == lifecycle_id,
            MarketRegime.model_version == REGIME_VERSION,
            MarketRegime.as_of_block <= as_of_block,
        )
        .order_by(MarketRegime.as_of_block.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    return row.label


def _latest_spot(rows: list[SubnetPoolSnapshot]) -> int | None:
    for row in reversed(rows):
        if row.spot_price_rao is not None:
            return whole_rao(row.spot_price_rao)
    return None


def _reserve_at(rows: list[SubnetPoolSnapshot], block_number: int) -> int | None:
    for row in reversed(rows):
        if row.block_number == block_number and row.tao_reserve_rao is not None:
            return whole_rao(row.tao_reserve_rao)
    return None


def spot_returns(session: Session, lifecycle_id: int, as_of_block: int) -> tuple[Decimal, ...] | None:
    """Adjacent returns at or before `as_of_block`. Only the block and the spot are read."""
    rows = session.execute(
        select(SubnetPoolSnapshot.block_number, SubnetPoolSnapshot.spot_price_rao)
        .where(
            SubnetPoolSnapshot.lifecycle_id == lifecycle_id,
            SubnetPoolSnapshot.block_number <= as_of_block,
            SubnetPoolSnapshot.spot_price_rao.is_not(None),
        )
        .order_by(SubnetPoolSnapshot.block_number)
    ).all()
    return returns_from_spots([(block, observed) for block, price in rows if (observed := whole_rao(price)) is not None])


def returns_from_spots(pairs: list[tuple[int, int]]) -> tuple[Decimal, ...] | None:
    """Sample of `(P_t - P_{t-1}) / P_{t-1}` for stored blocks that are one apart.

    A gap, a missing spot, or fewer than two changes stays missing. This is the
    same series `spot_features` uses.
    """
    values: list[Decimal] = []
    for (previous_block, previous), (block, current) in zip(pairs, pairs[1:]):
        if block != previous_block + 1:
            continue
        change = percent_change(Decimal(current), Decimal(previous))
        if change is None:
            continue
        values.append(change)
    if len(values) < 2:
        return None
    return tuple(values)


def _spot_pairs(rows: list[SubnetPoolSnapshot]) -> list[tuple[int, int]]:
    return [(row.block_number, price) for row in rows if (price := whole_rao(row.spot_price_rao)) is not None]
