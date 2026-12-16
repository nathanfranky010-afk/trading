"""Shadow sync from Postgres. The flag off returns before Redis is imported."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Block, MarketTransaction, SubnetLifecycle, SubnetPoolSnapshot, WhaleEvent
from app.realtime.facts import BlockFacts, aggregate_block, flow_legs, price_change

log = logging.getLogger("btis.realtime")


def shadow_sync(session: Session, settings) -> None:
    """Maintain the store when the flag is on. A failure does not affect the caller."""
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled:
        return
    if not realtime.redis_url:
        log.warning("realtime enabled without BTIS_REDIS_URL; store skipped")
        return
    try:
        import redis

        from app.realtime.store import FeatureStore
    except ImportError:
        log.warning("realtime store skipped: Redis client is not installed")
        return
    try:
        client = redis.Redis.from_url(realtime.redis_url, socket_timeout=0.5)
        store = FeatureStore(client, block_window=realtime.block_window, bar_window=realtime.bar_window)
        span = int(realtime.block_window) * max(int(realtime.bar_window), 1)
        newest = session.scalar(select(func.max(Block.block_number)))
        if newest is None:
            return
        tip = store.tip() if store.ready() else None
        if tip is None or int(newest) - int(tip) > span:
            store.hydrate(load_blocks(session, limit=span))
        else:
            for row in load_blocks(session, after=tip, limit=span, stamp=True):
                store.apply(row)
        _log_parity(session, store)
    except Exception as exc:
        log.warning("realtime store skipped: %s", type(exc).__name__)


def load_blocks(
    session: Session,
    *,
    after: int | None = None,
    limit: int | None = None,
    numbers: list[int] | None = None,
    stamp: bool = False,
) -> list[BlockFacts]:
    """Finalized blocks, newest last. Flows and whales use the analytics definitions."""
    columns = (Block.block_number, Block.block_hash, Block.inserted_at)
    if numbers is not None:
        statement = select(*columns).where(Block.block_number.in_(numbers)).order_by(Block.block_number)
    elif after is not None:
        statement = (
            select(*columns)
            .where(Block.block_number > int(after))
            .order_by(Block.block_number.desc())
            .limit(int(limit))
        )
    else:
        statement = select(*columns).order_by(Block.block_number.desc()).limit(int(limit))
    chosen = list(session.execute(statement).all())
    if not chosen:
        return []
    if numbers is None:
        chosen.reverse()
    numbers_found = [int(number) for number, _hash, _inserted in chosen]
    netuids = {
        int(row.id): int(row.netuid)
        for row in session.scalars(select(SubnetLifecycle)).all()
    }
    trades = _trades(session, numbers_found, netuids)
    whales = _whales(session, numbers_found, netuids)
    spots = _spots(session, numbers_found, netuids)
    built: list[BlockFacts] = []
    for number, block_hash, inserted_at in chosen:
        subnets = aggregate_block(
            trades=trades.get(int(number), []),
            whales=whales.get(int(number), []),
            spots=spots.get(int(number), {}),
        )
        arrived = inserted_at.timestamp() if stamp and inserted_at is not None else None
        built.append(
            BlockFacts(block_number=int(number), block_hash=str(block_hash), arrived_at=arrived, subnets=subnets)
        )
    return built


def _trades(session: Session, numbers: list[int], netuids: dict[int, int]) -> dict[int, list]:
    found: dict[int, list] = {}
    rows = session.scalars(select(MarketTransaction).where(MarketTransaction.block_number.in_(numbers))).all()
    for row in rows:
        netuid = netuids.get(int(row.lifecycle_id))
        if netuid is None:
            continue
        legs = flow_legs(row.tx_type, row.tao_rao, row.fee_rao, row.tao_gross_rao)
        if legs is None:
            continue
        found.setdefault(int(row.block_number), []).append((netuid, row.tx_type, legs[0], legs[1]))
    return found


def _whales(session: Session, numbers: list[int], netuids: dict[int, int]) -> dict[int, list]:
    found: dict[int, list] = {}
    rows = session.scalars(
        select(WhaleEvent).where(WhaleEvent.block_number.in_(numbers), WhaleEvent.lifecycle_id.is_not(None))
    ).all()
    rows.sort(key=lambda row: (row.block_number or 0, row.event_index or 0, row.id))
    seen: set[tuple[int, int | None]] = set()
    for row in rows:
        identity = (int(row.block_number or 0), row.event_index)
        if identity in seen:
            continue
        seen.add(identity)
        netuid = netuids.get(int(row.lifecycle_id))
        if netuid is None or row.block_number is None:
            continue
        found.setdefault(int(row.block_number), []).append(
            (netuid, row.event_index, row.event_type, _whole(row.value_tao_rao))
        )
    return found


def _spots(session: Session, numbers: list[int], netuids: dict[int, int]) -> dict[int, dict[int, int | None]]:
    found: dict[int, dict[int, int | None]] = {}
    rows = session.scalars(select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.block_number.in_(numbers))).all()
    for row in rows:
        netuid = netuids.get(int(row.lifecycle_id))
        if netuid is None:
            continue
        found.setdefault(int(row.block_number), {})[netuid] = _whole(row.spot_price_rao)
    return found


def _log_parity(session: Session, store) -> None:
    """Compare store totals with a fresh sum of the same blocks.

    The sum uses the capital-flow and whale formulas. A clock-aligned 5-minute
    capital-flow row is a different window, so it is not the comparison.
    """
    numbers = store.short_blocks()
    if not numbers:
        return
    rows = {row.block_number: row for row in load_blocks(session, numbers=numbers)}
    netuids = {netuid for row in rows.values() for netuid in row.subnets}
    bad = False
    for netuid in sorted(netuids):
        volume = net = buy = sell = events = 0
        spots: list[int | None] = []
        for number in numbers:
            fact = rows.get(number)
            slot = None if fact is None else fact.subnets.get(netuid)
            if slot is None:
                spots.append(None)
                continue
            volume += slot.volume_rao
            net += slot.net_flow_rao
            buy += slot.whale_buy_rao
            sell += slot.whale_sell_rao
            events += slot.whale_events
            spots.append(slot.spot_rao)
        live = store.read(netuid)
        expected = {
            "volume_rao": volume,
            "net_flow_rao": net,
            "whale_buy_rao": buy,
            "whale_sell_rao": sell,
            "whale_events": events,
            "price_change_rao": price_change(spots),
        }
        for name, value in expected.items():
            actual = getattr(live, name)
            if actual != value:
                bad = True
                log.warning("realtime parity netuid=%s %s store=%s recompute=%s", netuid, name, actual, value)
    if not bad:
        log.info("realtime parity ok blocks=%s", len(numbers))


def _whole(value) -> int | None:
    if value is None:
        return None
    return int(value)


__all__ = ["load_blocks", "shadow_sync"]
