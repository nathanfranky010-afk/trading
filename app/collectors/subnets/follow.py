"""Open lifecycles while blocks are collected. Discovery does not run on every block.

A NetworkAdded or NetworkRemoved event runs it. A pool with no open lifecycle
runs it at most once every SAFETY_BLOCKS. Collector start runs it once.
The chain read happens after the block commit. apply_discovery is unchanged.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.blocks.store import attach_pools, checkpoint
from app.collectors.subnets.discover import apply_discovery, read_subnet_observations
from app.database.models import Block, SubnetLifecycle

SAFETY_BLOCKS = 50
DISCOVERY_EVENTS = frozenset({"NetworkAdded", "NetworkRemoved"})
log = logging.getLogger("btis.collectors")


class DiscoverySchedule:
    """Remember the last discovery height so the safety net stays quiet."""

    def __init__(self, every: int = SAFETY_BLOCKS) -> None:
        self.every = every
        self.last_block: int | None = None


def has_network_event(bundle) -> bool:
    return any(event.event_name in DISCOVERY_EVENTS for event in bundle.events)


def missing_netuids(session: Session, bundle) -> list[int]:
    missing: list[int] = []
    for pool in bundle.pools:
        row = session.scalars(
            select(SubnetLifecycle.id).where(
                SubnetLifecycle.netuid == pool.netuid,
                SubnetLifecycle.ended_block.is_(None),
            )
        ).first()
        if row is None and pool.netuid not in missing:
            missing.append(pool.netuid)
    return missing


def discovery_reason(
    *,
    has_event: bool,
    missing: list[int],
    block: int,
    last_discovery_block: int | None,
    every: int,
) -> str | None:
    """Why this block should refresh lifecycles, or None to leave collection alone."""
    if has_event:
        return "event"
    if not missing:
        return None
    if last_discovery_block is None or block - last_discovery_block >= every:
        return "pool"
    return None


async def discover_at_start(reader, engine, schedule: DiscoverySchedule) -> None:
    """Read the current added set at the stored checkpoint. No checkpoint does nothing."""
    with Session(engine) as session:
        last, _hash = checkpoint(session)
        block = None if last is None else session.get(Block, last)
        number = None if block is None else block.block_number
        spec = None if block is None else block.spec_version
    if number is None or spec is None:
        return
    await run_discovery(reader, engine, number, int(spec), reason="start")
    schedule.last_block = number


async def discover_if_due(reader, engine, bundles, schedule: DiscoverySchedule) -> bool:
    """Refresh lifecycles when a committed bundle needs it, then attach its pools."""
    chosen = None
    reason = None
    for bundle in bundles:
        if has_network_event(bundle):
            chosen, reason = bundle, "event"
            break
        with Session(engine) as session:
            missing = missing_netuids(session, bundle)
        due = discovery_reason(
            has_event=False,
            missing=missing,
            block=bundle.number,
            last_discovery_block=schedule.last_block,
            every=schedule.every,
        )
        if due is not None:
            chosen, reason = bundle, due
            break
    if chosen is None:
        return False
    try:
        await run_discovery(reader, engine, chosen.number, int(chosen.spec_version), reason=reason or "pool")
    except Exception as exc:
        log.warning("subnet discovery skipped: %s", type(exc).__name__)
        return False
    schedule.last_block = chosen.number
    with Session(engine) as session:
        for bundle in bundles:
            attach_pools(session, bundle)
        session.commit()
    return True


async def run_discovery(reader, engine, height: int, spec_version: int, *, reason: str) -> int:
    """Read NetworksAdded at `height` and upsert lifecycles. The block row must exist."""
    observations = await read_subnet_observations(reader, height=height, spec_version=spec_version)
    with Session(engine) as session:
        if session.get(Block, height) is None:
            return 0
        apply_discovery(session, observations, height)
        session.commit()
    log.info(
        "subnet discovery reason=%s block=%s subnets=%s",
        reason,
        height,
        len(observations),
    )
    return len(observations)
