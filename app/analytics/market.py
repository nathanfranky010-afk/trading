"""Global and subnet research rows from stored BTIS facts.

A window shorter than the stored span is not published. Root is omitted.
A missing reserve, trade scan, or quote stays NULL and is not stored as zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import MarketOverview, SubnetAnalysisSnapshot

MODEL_VERSION = "btas-market-v1"
WINDOW_SECONDS = {
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 4 * 3600,
    "24h": 86400,
    "7d": 7 * 86400,
    "30d": 30 * 86400,
}


@dataclass(frozen=True)
class LifecycleView:
    lifecycle_id: int
    netuid: int
    market_kind: str
    registered_at_block: int
    first_seen_block: int
    ended_block: int | None = None


@dataclass(frozen=True)
class PoolPoint:
    block_number: int
    block_time: datetime
    lifecycle_id: int
    tao_reserve_rao: int | None
    alpha_reserve_rao: int | None
    spot_price_rao: int | None


@dataclass(frozen=True)
class MarketInputs:
    lifecycles: tuple[LifecycleView, ...]
    pools: tuple[PoolPoint, ...]
    tao_usd: Decimal | None = None


def closed_bucket(first: datetime, last: datetime, window: str) -> datetime | None:
    """Last bucket of `window` that fits inside the observed span, or none."""
    duration = WINDOW_SECONDS[window]
    if (last - first).total_seconds() < duration:
        return None
    end_epoch = int(last.timestamp()) - (int(last.timestamp()) % duration)
    start_epoch = end_epoch - duration
    if start_epoch < int(first.timestamp()):
        return None
    return datetime.fromtimestamp(start_epoch, tz=timezone.utc)


def liquidity_tao_rao(inputs: MarketInputs, as_of_block: int) -> int | None:
    """Sum of TAO reserves for AMM lifecycles open at `as_of_block`.

    Root is excluded. One missing reserve makes the sum NULL.
    """
    latest = _latest_pools(inputs.pools, as_of_block)
    total = 0
    eligible = 0
    for lifecycle in inputs.lifecycles:
        if not _open_amm(lifecycle, as_of_block):
            continue
        eligible += 1
        point = latest.get(lifecycle.lifecycle_id)
        if point is None or point.tao_reserve_rao is None:
            return None
        total += point.tao_reserve_rao
    if eligible == 0:
        return None
    return total


def overview_row(inputs: MarketInputs, window: str) -> MarketOverview | None:
    times = [point.block_time for point in inputs.pools]
    if not times:
        return None
    first, last = min(times), max(times)
    bucket = closed_bucket(first, last, window)
    if bucket is None:
        return None
    end = bucket + timedelta(seconds=WINDOW_SECONDS[window])
    inside = [point for point in inputs.pools if bucket <= point.block_time < end]
    if not inside:
        return None
    as_of = max(point.block_number for point in inside)
    covered = [point.block_number for point in inputs.pools if point.block_number <= as_of]
    liquidity = liquidity_tao_rao(inputs, as_of)
    return MarketOverview(
        window=window,
        bucket_start=bucket,
        as_of_block=as_of,
        coverage_start_block=min(covered),
        coverage_end_block=as_of,
        observed=True,
        tao_usd_return=None,
        advancing_count=None,
        declining_count=None,
        executed_volume_tao_rao=None,
        net_flow_tao_rao=None,
        volatility=None,
        liquidity_tao_rao=None if liquidity is None else Decimal(liquidity),
        concentration=None,
        model_version=MODEL_VERSION,
    )


def subnet_rows(inputs: MarketInputs, as_of_block: int) -> list[SubnetAnalysisSnapshot]:
    latest = _latest_pools(inputs.pools, as_of_block)
    rows: list[SubnetAnalysisSnapshot] = []
    for lifecycle in inputs.lifecycles:
        if lifecycle.market_kind != "alpha_amm" or lifecycle.first_seen_block > as_of_block:
            continue
        point = latest.get(lifecycle.lifecycle_id)
        rows.append(
            SubnetAnalysisSnapshot(
                lifecycle_id=lifecycle.lifecycle_id,
                as_of_block=as_of_block,
                netuid=lifecycle.netuid,
                market_kind=lifecycle.market_kind,
                spot_price_rao=None if point is None or point.spot_price_rao is None else Decimal(point.spot_price_rao),
                tao_usd=inputs.tao_usd,
                tao_reserve_rao=None if point is None or point.tao_reserve_rao is None else Decimal(point.tao_reserve_rao),
                alpha_reserve_rao=None if point is None or point.alpha_reserve_rao is None else Decimal(point.alpha_reserve_rao),
                executed_volume_tao_rao=None,
                drawdown=None,
                age_blocks=as_of_block - lifecycle.registered_at_block,
                fundamental_source=None,
                fundamental_observed_at=None,
                model_version=MODEL_VERSION,
            )
        )
    return rows


def store_overview(session: Session, row: MarketOverview) -> None:
    current = session.get(MarketOverview, (row.window, row.bucket_start))
    if current is None:
        session.add(row)
        return
    for name in (
        "as_of_block",
        "coverage_start_block",
        "coverage_end_block",
        "observed",
        "tao_usd_return",
        "advancing_count",
        "declining_count",
        "executed_volume_tao_rao",
        "net_flow_tao_rao",
        "volatility",
        "liquidity_tao_rao",
        "concentration",
        "model_version",
    ):
        setattr(current, name, getattr(row, name))


def store_subnet_rows(session: Session, rows: list[SubnetAnalysisSnapshot]) -> None:
    for row in rows:
        current = session.get(SubnetAnalysisSnapshot, (row.lifecycle_id, row.as_of_block))
        if current is None:
            session.add(row)
            continue
        for name in (
            "netuid",
            "market_kind",
            "spot_price_rao",
            "tao_usd",
            "tao_reserve_rao",
            "alpha_reserve_rao",
            "executed_volume_tao_rao",
            "drawdown",
            "age_blocks",
            "fundamental_source",
            "fundamental_observed_at",
            "model_version",
        ):
            setattr(current, name, getattr(row, name))


def stored_overviews(session: Session) -> list[MarketOverview]:
    return list(session.scalars(select(MarketOverview).order_by(MarketOverview.bucket_start)))


def _latest_pools(pools: tuple[PoolPoint, ...], as_of_block: int) -> dict[int, PoolPoint]:
    latest: dict[int, PoolPoint] = {}
    for point in pools:
        if point.block_number > as_of_block:
            continue
        current = latest.get(point.lifecycle_id)
        if current is None or point.block_number >= current.block_number:
            latest[point.lifecycle_id] = point
    return latest


def reduced_window_pools(pools: tuple[PoolPoint, ...], as_of_block: int, window: str) -> tuple[PoolPoint, ...]:
    """Pools overview_row needs for one window. The rest of history does not change the row."""
    eligible = [point for point in pools if point.block_number <= as_of_block]
    if not eligible:
        return ()
    first = min(point.block_time for point in eligible)
    last = max(point.block_time for point in eligible)
    bucket = closed_bucket(first, last, window)
    kept = [
        min(eligible, key=lambda point: (point.block_time, point.block_number, point.lifecycle_id)),
        max(eligible, key=lambda point: (point.block_time, point.block_number, point.lifecycle_id)),
        min(eligible, key=lambda point: (point.block_number, point.lifecycle_id)),
    ]
    if bucket is not None:
        end = bucket + timedelta(seconds=WINDOW_SECONDS[window])
        inside = [point for point in eligible if bucket <= point.block_time < end]
        if inside:
            as_of = max(point.block_number for point in inside)
            kept.append(max(inside, key=lambda point: (point.block_number, point.lifecycle_id)))
            kept.extend(_latest_pools(tuple(eligible), as_of).values())
    return tuple({(point.block_number, point.lifecycle_id): point for point in kept}.values())


def reduced_head_pools(pools: tuple[PoolPoint, ...], as_of_block: int) -> tuple[PoolPoint, ...]:
    """Latest pool per lifecycle at `as_of_block`. subnet_rows reads nothing older."""
    eligible = tuple(point for point in pools if point.block_number <= as_of_block)
    return tuple(_latest_pools(eligible, as_of_block).values())


def _open_amm(lifecycle: LifecycleView, as_of_block: int) -> bool:
    if lifecycle.market_kind != "alpha_amm":
        return False
    if lifecycle.first_seen_block > as_of_block:
        return False
    return lifecycle.ended_block is None or lifecycle.ended_block > as_of_block
