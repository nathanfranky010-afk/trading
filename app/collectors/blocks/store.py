"""Write one finalized block and its checkpoint in the caller's transaction."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.blocks.decode import BlockBundle, PoolView
from app.database.models import (
    Block,
    BlockchainEvent,
    CollectionCheckpoint,
    Extrinsic,
    RuntimeUpgrade,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)

STREAM = "live_blocks"
_DROP_WARN_BLOCKS = 50
_drop_warned: dict[int, int] = {}


def note_dropped_pool(netuid: int, block_number: int) -> None:
    """Warn when a pool is skipped. The same netuid is quiet for fifty blocks."""
    previous = _drop_warned.get(netuid)
    if previous is not None and block_number - previous < _DROP_WARN_BLOCKS:
        return
    _drop_warned[netuid] = block_number
    logging.getLogger("btis.collectors").warning(
        "pool dropped; netuid %s has no open lifecycle at block %s",
        netuid,
        block_number,
    )


def stage_block(
    session: Session,
    bundle: BlockBundle,
    *,
    source: str = "live",
    stream: str = STREAM,
) -> str:
    """Insert raw facts and move the checkpoint. The caller commits."""
    existing = session.get(Block, bundle.number)
    if existing is not None and existing.block_hash == bundle.block_hash:
        return "duplicate"
    session.add(
        Block(
            block_number=bundle.number,
            block_hash=bundle.block_hash,
            parent_hash=bundle.parent_hash,
            state_root=bundle.state_root,
            extrinsics_root=bundle.extrinsics_root,
            block_time=bundle.block_time,
            spec_version=bundle.spec_version,
            extrinsic_count=len(bundle.extrinsics),
            event_count=len(bundle.events),
            source=source,
        )
    )
    session.flush()
    for row in bundle.extrinsics:
        session.add(
            Extrinsic(
                block_number=bundle.number,
                extrinsic_index=row.index,
                extrinsic_hash=row.extrinsic_hash,
                module=row.module,
                function=row.function,
                signer=row.signer,
                success=row.success,
                fee_rao=None if row.fee_rao is None else Decimal(row.fee_rao),
                tip_rao=None if row.tip_rao is None else Decimal(row.tip_rao),
                call_json=row.call_json,
                decode_status=row.decode_status,
            )
        )
    session.flush()
    for event in bundle.events:
        session.add(
            BlockchainEvent(
                block_number=bundle.number,
                event_index=event.event_index,
                extrinsic_index=event.extrinsic_index,
                phase=event.phase,
                module=event.module,
                event_name=event.event_name,
                attributes=event.attributes if event.attributes is not None else [],
                attribute_shape=event.attribute_shape,
                topics=event.topics,
            )
        )
    for pool in bundle.pools:
        _stage_pool(session, bundle, pool)
    note_runtime(session, bundle, source=source)
    _set_checkpoint(session, bundle.number, bundle.block_hash, bundle.spec_version, stream)
    session.flush()
    return "staged"


def note_runtime(session: Session, bundle: BlockBundle, *, source: str = "live") -> None:
    """Record a `System.CodeUpdated` block and the first block of the next runtime."""
    if any(event.module == "System" and event.event_name == "CodeUpdated" for event in bundle.events):
        row = _upgrade_at(session, RuntimeUpgrade.code_updated_block, bundle.number)
        if row is None:
            row = RuntimeUpgrade(
                code_updated_block=bundle.number,
                from_spec=bundle.spec_version,
                spec_name=bundle.spec_name,
                source=source,
            )
            session.add(row)
        following = session.get(Block, bundle.number + 1)
        if following is not None and following.spec_version is not None:
            row.first_block, row.to_spec = following.block_number, following.spec_version
        session.flush()
    previous = session.get(Block, bundle.number - 1)
    if previous is None or _upgrade_at(session, RuntimeUpgrade.first_block, bundle.number) is not None:
        return
    pending = _upgrade_at(session, RuntimeUpgrade.code_updated_block, previous.block_number)
    if pending is not None:
        pending.first_block, pending.to_spec = bundle.number, bundle.spec_version
    elif previous.spec_version is not None and previous.spec_version != bundle.spec_version:
        session.add(
            RuntimeUpgrade(
                first_block=bundle.number,
                from_spec=previous.spec_version,
                to_spec=bundle.spec_version,
                spec_name=bundle.spec_name,
                source=source,
            )
        )
    session.flush()


def _upgrade_at(session: Session, column, number: int) -> RuntimeUpgrade | None:
    return session.scalars(select(RuntimeUpgrade).where(column == number)).one_or_none()


def rewind_above(session: Session, keep_hash: str) -> int | None:
    """Delete facts above the stored block with this hash. Returns that height."""
    kept = session.scalars(select(Block).where(Block.block_hash == keep_hash)).one_or_none()
    if kept is None:
        return None
    connection = session.connection()
    connection.exec_driver_sql(
        "DELETE FROM btis.runtime_upgrades WHERE code_updated_block > %s"
        " OR (code_updated_block IS NULL AND first_block > %s)",
        (kept.block_number, kept.block_number),
    )
    connection.exec_driver_sql(
        "UPDATE btis.runtime_upgrades SET first_block = NULL, to_spec = NULL WHERE first_block > %s",
        (kept.block_number,),
    )
    for table in ("blockchain_events", "extrinsics", "subnet_pool_snapshots", "blocks"):
        session.connection().exec_driver_sql(
            f"DELETE FROM btis.{table} WHERE block_number > %s",
            (kept.block_number,),
        )
    session.expire_all()
    _set_checkpoint(session, kept.block_number, kept.block_hash, kept.spec_version)
    session.flush()
    return kept.block_number


def checkpoint(session: Session) -> tuple[int | None, str | None]:
    row = session.get(CollectionCheckpoint, STREAM)
    if row is None:
        return None, None
    return row.last_block, row.last_hash


def _set_checkpoint(
    session: Session,
    number: int,
    block_hash: str,
    spec_version: int | None,
    stream: str = STREAM,
) -> None:
    row = session.get(CollectionCheckpoint, stream)
    if row is None:
        row = CollectionCheckpoint(stream=stream)
        session.add(row)
    row.last_block = number
    row.last_hash = block_hash
    row.spec_version = spec_version
    row.updated_at = datetime.now(timezone.utc)


def attach_pools(session: Session, bundle: BlockBundle) -> int:
    """Store pool rows for a block that is already committed. Existing rows stay."""
    stored = 0
    for pool in bundle.pools:
        lifecycle = session.scalars(
            select(SubnetLifecycle).where(
                SubnetLifecycle.netuid == pool.netuid,
                SubnetLifecycle.ended_block.is_(None),
            )
        ).one_or_none()
        if lifecycle is None:
            note_dropped_pool(pool.netuid, bundle.number)
            continue
        if session.get(SubnetPoolSnapshot, (bundle.number, lifecycle.id)) is not None:
            continue
        _stage_pool(session, bundle, pool)
        stored += 1
    return stored


def _stage_pool(
    session: Session,
    bundle: BlockBundle,
    pool: PoolView,
    lifecycle: SubnetLifecycle | None = None,
) -> None:
    """Insert one pool row. The live path looks up the open lifecycle when none is passed."""
    if lifecycle is None:
        lifecycle = session.scalars(
            select(SubnetLifecycle).where(
                SubnetLifecycle.netuid == pool.netuid,
                SubnetLifecycle.ended_block.is_(None),
            )
        ).one_or_none()
        if lifecycle is None:
            note_dropped_pool(pool.netuid, bundle.number)
            return
    info = pool.dynamic_info
    session.add(
        SubnetPoolSnapshot(
            block_number=bundle.number,
            lifecycle_id=lifecycle.id,
            tao_reserve_rao=_rao(info.get("tao_in")),
            alpha_reserve_rao=_rao(info.get("alpha_in")),
            alpha_outstanding_rao=_rao(info.get("alpha_out")),
            tao_in_emission_rao=_rao(info.get("tao_in_emission")),
            alpha_in_emission_rao=_rao(info.get("alpha_in_emission")),
            alpha_out_emission_rao=_rao(info.get("alpha_out_emission")),
            pending_alpha_emission_rao=_rao(info.get("pending_alpha_emission")),
            pending_root_emission_rao=_rao(info.get("pending_root_emission")),
            volume_counter=_rao(info.get("subnet_volume")),
            moving_price_bits=_bits(info.get("moving_price")),
            gamma_price_bits=None if pool.gamma_price_bits is None else Decimal(pool.gamma_price_bits),
            quote_weight_bits=None if pool.quote_weight_bits is None else Decimal(pool.quote_weight_bits),
            fee_rate=pool.fee_rate,
            spot_price_rao=None if pool.spot_price_rao is None else Decimal(pool.spot_price_rao),
            dynamic_info=info,
        )
    )


def _rao(value: object) -> Decimal | None:
    if value is None:
        return None
    return Decimal(int(value))


def _bits(value: object) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get("bits")
    if value is None:
        return None
    return Decimal(int(value))
