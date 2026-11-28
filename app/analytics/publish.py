"""Publish stored pool facts. A checkpoint is written only for rows this pass stored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.market import (
    WINDOW_SECONDS,
    LifecycleView,
    MarketInputs,
    PoolPoint,
    closed_bucket,
    overview_row,
    store_overview,
    store_subnet_rows,
    subnet_rows,
)
from app.database.models import Block, CollectionCheckpoint, SubnetLifecycle, SubnetPoolSnapshot
from app.database.partitions import ensure_upcoming_partitions

INGESTION_STREAM = "live_blocks"
OVERVIEW_STREAM = "analytics_market_overviews"
ANALYSIS_STREAM = "analytics_subnet_analysis"


@dataclass(frozen=True)
class PublishResult:
    overviews: int
    snapshots: int
    streams: tuple[str, ...]


def publish(session: Session) -> PublishResult:
    """Read `live_blocks` and stored pools. Leave checkpoints unchanged when nothing is stored."""
    ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if ingestion is None or ingestion.last_block is None:
        return PublishResult(0, 0, ())
    lifecycles = _lifecycles(session)
    head = _latest_pools(session, ingestion.last_block)
    span = _span(session, ingestion.last_block)
    streams: list[str] = []
    overviews = 0
    for window in WINDOW_SECONDS:
        row = _overview(lifecycles, span, window, session, ingestion.last_block)
        if row is None:
            continue
        ensure_upcoming_partitions(
            session.connection(),
            anchor_block=ingestion.last_block,
            anchor_time=row.bucket_start,
        )
        store_overview(session, row)
        overviews += 1
    if overviews:
        _mark(session, OVERVIEW_STREAM, ingestion)
        streams.append(OVERVIEW_STREAM)
    snapshots = subnet_rows(MarketInputs(tuple(lifecycles), head), ingestion.last_block)
    if snapshots:
        store_subnet_rows(session, snapshots)
        _mark(session, ANALYSIS_STREAM, ingestion)
        streams.append(ANALYSIS_STREAM)
    session.flush()
    _guard(session, ingestion)
    session.expunge_all()
    return PublishResult(overviews, len(snapshots), tuple(streams))


def _overview(lifecycles: list[LifecycleView], span: tuple[PoolPoint, PoolPoint, PoolPoint] | None, window: str, session: Session, head: int):
    if span is None:
        return None
    earliest, latest, _oldest = span
    bucket = closed_bucket(earliest.block_time, latest.block_time, window)
    if bucket is None:
        return None
    end = bucket + timedelta(seconds=WINDOW_SECONDS[window])
    inside = _one(
        session,
        select(
            SubnetPoolSnapshot.block_number,
            SubnetPoolSnapshot.lifecycle_id,
            SubnetPoolSnapshot.tao_reserve_rao,
            SubnetPoolSnapshot.alpha_reserve_rao,
            SubnetPoolSnapshot.spot_price_rao,
            Block.block_time,
        )
        .join(Block, Block.block_number == SubnetPoolSnapshot.block_number)
        .where(
            SubnetPoolSnapshot.block_number <= head,
            Block.block_time >= bucket,
            Block.block_time < end,
        )
        .order_by(SubnetPoolSnapshot.block_number.desc())
        .limit(1),
    )
    if inside is None:
        return None
    as_of = int(inside.block_number)
    pools = (earliest, latest, span[2], _point(inside), *_latest_pools(session, as_of))
    return overview_row(MarketInputs(tuple(lifecycles), pools), window)


def _lifecycles(session: Session) -> list[LifecycleView]:
    rows = session.execute(
        select(
            SubnetLifecycle.id,
            SubnetLifecycle.netuid,
            SubnetLifecycle.market_kind,
            SubnetLifecycle.registered_at_block,
            SubnetLifecycle.first_seen_block,
            SubnetLifecycle.ended_block,
        )
    )
    return [
        LifecycleView(int(row.id), int(row.netuid), row.market_kind, int(row.registered_at_block), int(row.first_seen_block), None if row.ended_block is None else int(row.ended_block))
        for row in rows
    ]


def _span(session: Session, as_of_block: int) -> tuple[PoolPoint, PoolPoint, PoolPoint] | None:
    base = (
        select(
            SubnetPoolSnapshot.block_number,
            SubnetPoolSnapshot.lifecycle_id,
            SubnetPoolSnapshot.tao_reserve_rao,
            SubnetPoolSnapshot.alpha_reserve_rao,
            SubnetPoolSnapshot.spot_price_rao,
            Block.block_time,
        )
        .join(Block, Block.block_number == SubnetPoolSnapshot.block_number)
        .where(SubnetPoolSnapshot.block_number <= as_of_block)
    )
    earliest = _one(session, base.order_by(Block.block_time, SubnetPoolSnapshot.block_number, SubnetPoolSnapshot.lifecycle_id).limit(1))
    if earliest is None:
        return None
    latest = _one(session, base.order_by(Block.block_time.desc(), SubnetPoolSnapshot.block_number.desc(), SubnetPoolSnapshot.lifecycle_id.desc()).limit(1))
    oldest = _one(session, base.order_by(SubnetPoolSnapshot.block_number, SubnetPoolSnapshot.lifecycle_id).limit(1))
    return _point(earliest), _point(latest), _point(oldest)


def _latest_pools(session: Session, as_of_block: int) -> tuple[PoolPoint, ...]:
    ranked = (
        select(
            SubnetPoolSnapshot.block_number,
            SubnetPoolSnapshot.lifecycle_id,
            SubnetPoolSnapshot.tao_reserve_rao,
            SubnetPoolSnapshot.alpha_reserve_rao,
            SubnetPoolSnapshot.spot_price_rao,
            Block.block_time,
        )
        .join(Block, Block.block_number == SubnetPoolSnapshot.block_number)
        .where(SubnetPoolSnapshot.block_number <= as_of_block)
        .distinct(SubnetPoolSnapshot.lifecycle_id)
        .order_by(SubnetPoolSnapshot.lifecycle_id, SubnetPoolSnapshot.block_number.desc())
    )
    return tuple(_point(row) for row in session.execute(ranked))


def _one(session: Session, statement):
    return session.execute(statement).first()


def _point(row) -> PoolPoint:
    return PoolPoint(
        int(row.block_number),
        row.block_time,
        int(row.lifecycle_id),
        _rao(row.tao_reserve_rao),
        _rao(row.alpha_reserve_rao),
        _rao(row.spot_price_rao),
    )


def _mark(session: Session, stream: str, ingestion: CollectionCheckpoint) -> None:
    row = session.get(CollectionCheckpoint, stream)
    if row is None:
        row = CollectionCheckpoint(stream=stream)
        session.add(row)
    row.last_block = ingestion.last_block
    row.last_hash = ingestion.last_hash
    row.spec_version = ingestion.spec_version
    row.updated_at = datetime.now(timezone.utc)


def _guard(session: Session, ingestion: CollectionCheckpoint) -> None:
    stored = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if stored is None or stored.last_block != ingestion.last_block or stored.last_hash != ingestion.last_hash:
        raise RuntimeError("analytics publish changed the ingestion checkpoint")


def _rao(value: Decimal | None) -> int | None:
    if value is None:
        return None
    return int(value)
