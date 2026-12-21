"""Shadow sync from Postgres. The flag off returns before Redis is imported."""

from __future__ import annotations

import logging
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Block, MarketTransaction, SubnetLifecycle, SubnetPoolSnapshot, WhaleEvent
from app.realtime.facts import BlockFacts, aggregate_block, flow_legs, price_change

log = logging.getLogger("btis.realtime")

_CONNECT_TIMEOUT = 0.2
CHANNEL = "btis:rt:block"


def shadow_sync(session: Session, settings) -> None:
    """Maintain the store when the flag is on. A failure does not affect the caller."""
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled:
        return
    if not realtime.redis_url:
        log.warning("realtime enabled without BTIS_REDIS_URL; store skipped")
        return
    try:
        redis = _load_redis()
    except ImportError:
        log.warning("realtime store skipped: Redis client is not installed; pip install 'btis[realtime]'")
        return
    started = time.perf_counter()
    try:
        from app.realtime.store import FeatureStore

        client = connect(redis, realtime.redis_url)
        store = FeatureStore(client, block_window=realtime.block_window, bar_window=realtime.bar_window)
        span = int(realtime.block_window) * max(int(realtime.bar_window), 1)
        newest = session.scalar(select(func.max(Block.block_number)))
        if newest is None:
            return
        tip = store.tip() if store.ready() else None
        if tip is None or int(newest) - int(tip) > span:
            blocks = store.hydrate(load_blocks(session, limit=span))
        else:
            floor = max(0, int(tip) - int(realtime.block_window))
            rows = load_blocks(session, after=floor, limit=span, stamp=True)
            for row in rows:
                outcome = store.apply(row, refresh=True)
                if reconcile_notifies(outcome, realtime):
                    announce(client, row, outcome)
            blocks = len(rows)
        parity = _log_parity(session, store)
        elapsed_ms = (time.perf_counter() - started) * 1000
        log.info("realtime pass blocks=%s update_ms=%.1f parity=%s", blocks, elapsed_ms, parity)
    except Exception as exc:
        log.warning("realtime store skipped: %s", type(exc).__name__)


def maybe_intake(engine, settings, numbers, arrived_at: float | None = None) -> None:
    """Update the store from blocks just committed. The flag off returns before Redis is opened."""
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled or not getattr(realtime, "intake", False):
        return
    if not numbers:
        return
    with Session(engine) as session:
        intake_sync(session, settings, [int(number) for number in numbers], arrived_at=arrived_at)


def intake_sync(session: Session, settings, numbers: list[int], arrived_at: float | None = None) -> None:
    """Apply finalized blocks that just landed. Analytics later reconciles the same hashes."""
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled or not getattr(realtime, "intake", False):
        return
    if not realtime.redis_url or not numbers:
        return
    try:
        redis = _load_redis()
    except ImportError:
        log.warning("realtime store skipped: Redis client is not installed; pip install 'btis[realtime]'")
        return
    started = time.perf_counter()
    try:
        from app.realtime.store import FeatureStore

        client = connect(redis, realtime.redis_url)
        store = FeatureStore(client, block_window=realtime.block_window, bar_window=realtime.bar_window)
        rows = load_blocks(session, numbers=list(numbers), stamp=False)
        enrich_unclassified(session, rows, settings)
        stamp = time.time() if arrived_at is None else float(arrived_at)
        for row in rows:
            row.arrived_at = stamp
            outcome = store.apply(row)
            # A stored finalized block is announced on intake so paper can wake.
            # Strategies still listen only when strategy_on_block is on.
            if outcome in {"inserted", "replaced"}:
                announce(client, row, outcome)
            _trace_intake(session, settings, row, stamp)
        elapsed_ms = (time.perf_counter() - started) * 1000
        latency_ms = max(0.0, time.time() - stamp) * 1000
        log.info(
            "realtime intake blocks=%s update_ms=%.3f arrival_to_store_ms=%.3f",
            len(rows),
            elapsed_ms,
            latency_ms,
        )
    except Exception as exc:
        log.warning("realtime intake skipped: %s", type(exc).__name__)


def reconcile_notifies(outcome: str, realtime) -> bool:
    """A refresh of blocks already stored does not wake listeners. A new block does, when that flag is on."""
    return outcome == "inserted" and bool(getattr(realtime, "strategy_on_block", False))


def _trace_intake(session, settings, facts: BlockFacts, stamp: float) -> None:
    from app.realtime.latency import mark_stage

    header = session.get(Block, facts.block_number)
    if header is not None:
        mark_stage(settings, facts.block_number, "produced", at=header.block_time.timestamp())
        if header.inserted_at is not None:
            mark_stage(settings, facts.block_number, "stored", at=header.inserted_at.timestamp())
    mark_stage(settings, facts.block_number, "store_updated", at=stamp)


def announce(client, facts: BlockFacts, outcome: str) -> None:
    """Tell listeners a block is in the store. An unchanged block is not announced."""
    if outcome not in {"inserted", "replaced", "refreshed"}:
        return
    import json

    from app.realtime.store import BLOCKS_PER_BAR

    closed = int(facts.block_number) % BLOCKS_PER_BAR == BLOCKS_PER_BAR - 1
    client.publish(
        CHANNEL,
        json.dumps(
            {"block": int(facts.block_number), "hash": facts.block_hash, "bar_closed": closed, "outcome": outcome},
            separators=(",", ":"),
        ),
    )


def enrich_unclassified(session: Session, rows: list[BlockFacts], settings) -> None:
    """Fill flow and whale facts from the block's events when analytics has not classified them yet."""
    if not rows:
        return
    numbers = [row.block_number for row in rows]
    classified = set(
        session.scalars(select(MarketTransaction.block_number).where(MarketTransaction.block_number.in_(numbers)))
    )
    pending = [row for row in rows if row.block_number not in classified]
    if not pending:
        return
    from app.processing.trades import FEE_RATE, classify_stake
    from app.processing.wallets import buy_hits, sell_hits
    from app.realtime.facts import aggregate_block

    whales_settings = getattr(settings, "whales", None)
    for row in pending:
        trades, whales = _classified_events(session, row.block_number, whales_settings, FEE_RATE, classify_stake, buy_hits, sell_hits)
        spots = {netuid: fact.spot_rao for netuid, fact in row.subnets.items()}
        row.subnets = aggregate_block(trades=trades, whales=whales, spots=spots)
        row.whales_provisional = True


def _classified_events(session, block_number, whales_settings, fee_rate, classify_stake, buy_hits, sell_hits):
    from app.analytics.pipeline import STAKE_EVENTS, _companion_names, _lifecycle_at
    from app.database.models import BlockchainEvent, Block, SubnetPoolSnapshot

    header = session.get(Block, int(block_number))
    spec = 491 if header is None or header.spec_version is None else int(header.spec_version)
    events = session.scalars(
        select(BlockchainEvent)
        .where(BlockchainEvent.block_number == int(block_number))
        .order_by(BlockchainEvent.event_index)
    ).all()
    companions: dict[int | None, set[str]] = {}
    trades = []
    whales = []
    seen_sizes: dict[int, list[int]] = {}
    for event in events:
        if event.extrinsic_index not in companions:
            companions[event.extrinsic_index] = set(_companion_names(session, event.block_number, event.extrinsic_index))
        if event.module != "SubtensorModule" or event.event_name not in STAKE_EVENTS:
            continue
        attributes = event.attributes
        if not isinstance(attributes, list) or len(attributes) < 6:
            continue
        lifecycle = _lifecycle_at(session, int(attributes[4]), event.block_number)
        if lifecycle is None:
            continue
        pool = session.get(SubnetPoolSnapshot, (event.block_number, lifecycle.id))
        rate = fee_rate if pool is None or pool.fee_rate is None else int(pool.fee_rate)
        try:
            trade = classify_stake(
                event.event_name,
                attributes,
                market_kind=lifecycle.market_kind,
                companion_events=companions[event.extrinsic_index],
                fee_rate=rate,
                spec_version=spec,
            )
        except Exception:
            continue
        if trade is None:
            continue
        netuid = int(lifecycle.netuid)
        trades.append((netuid, trade.tx_type, trade.tao_net_rao, trade.tao_gross_rao))
        if whales_settings is None:
            continue
        reserve = None if pool is None or pool.tao_reserve_rao is None else int(pool.tao_reserve_rao)
        history = seen_sizes.get(lifecycle.id, [])
        hits = buy_hits(trade, whales_settings, reserve_tao_rao=reserve, history_tao_rao=history) + sell_hits(
            trade, whales_settings, reserve_tao_rao=reserve, history_tao_rao=history
        )
        if trade.tx_type in {"alpha_buy", "alpha_sell"} and trade.tao_rao is not None:
            seen_sizes.setdefault(lifecycle.id, []).append(int(trade.tao_rao))
        for hit in hits:
            whales.append((netuid, event.event_index, hit.event_type, hit.value_tao_rao))
    return trades, whales


def _load_redis():
    import redis

    return redis


def connect(redis, url: str):
    """One attempt, short socket timeouts. An unreachable host fails in well under a second."""
    from redis.backoff import NoBackoff
    from redis.retry import Retry

    return redis.Redis.from_url(
        url,
        socket_connect_timeout=_CONNECT_TIMEOUT,
        socket_timeout=_CONNECT_TIMEOUT,
        retry_on_timeout=False,
        retry=Retry(NoBackoff(), 0),
    )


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


def _log_parity(session: Session, store) -> str:
    """Compare one snapshot of the store with a fresh sum of the same blocks.

    The sum uses the capital-flow and whale formulas. A clock-aligned 5-minute
    capital-flow row is a different window, so it is not the comparison.
    """
    numbers = store.short_blocks()
    if not numbers:
        return "empty"
    live = store.snapshot()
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
        actual = live.get(netuid)
        expected = {
            "volume_rao": volume,
            "net_flow_rao": net,
            "whale_buy_rao": buy,
            "whale_sell_rao": sell,
            "whale_events": events,
            "price_change_rao": price_change(spots),
        }
        for name, value in expected.items():
            found = None if actual is None else actual.get(name)
            if found != value:
                bad = True
                log.warning("realtime parity netuid=%s %s store=%s recompute=%s", netuid, name, found, value)
    return "mismatch" if bad else "ok"


def _whole(value) -> int | None:
    if value is None:
        return None
    return int(value)


__all__ = ["load_blocks", "shadow_sync"]
