"""Publish stored pool facts. A checkpoint is written only for rows this pass stored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.market import (
    WINDOW_SECONDS,
    LifecycleView,
    MarketInputs,
    PoolPoint,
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
    inputs = _inputs(session, ingestion.last_block)
    streams: list[str] = []
    overviews = 0
    for window in WINDOW_SECONDS:
        row = overview_row(inputs, window)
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
    snapshots = subnet_rows(inputs, ingestion.last_block)
    if snapshots:
        store_subnet_rows(session, snapshots)
        _mark(session, ANALYSIS_STREAM, ingestion)
        streams.append(ANALYSIS_STREAM)
    session.flush()
    _guard(session, ingestion)
    return PublishResult(overviews, len(snapshots), tuple(streams))


def _inputs(session: Session, as_of_block: int) -> MarketInputs:
    lifecycles = []
    for row in session.scalars(select(SubnetLifecycle)):
        lifecycles.append(
            LifecycleView(
                row.id,
                row.netuid,
                row.market_kind,
                row.registered_at_block,
                row.first_seen_block,
                row.ended_block,
            )
        )
    times = {
        row.block_number: row.block_time
        for row in session.scalars(select(Block).where(Block.block_number <= as_of_block))
    }
    pools = []
    stored = session.scalars(
        select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.block_number <= as_of_block)
    )
    for pool in stored:
        pools.append(
            PoolPoint(
                pool.block_number,
                times[pool.block_number],
                pool.lifecycle_id,
                _rao(pool.tao_reserve_rao),
                _rao(pool.alpha_reserve_rao),
                _rao(pool.spot_price_rao),
            )
        )
    return MarketInputs(tuple(lifecycles), tuple(pools))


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
