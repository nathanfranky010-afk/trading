"""Run the finalized collector until the task is cancelled."""

from __future__ import annotations

import asyncio
import logging
import time

from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.blockchain.market import MarketStateReader
from app.blockchain.runtimes import runtime_profile
from app.blockchain.sdk import SdkChainReader
from app.collectors.blocks.decode import (
    BlockBundle,
    PoolView,
    json_safe,
    normalize_events,
    normalize_extrinsics,
)
from app.collectors.blocks.loop import Header, ingest, next_header
from app.collectors.blocks.store import checkpoint
from app.config.settings import Settings
from app.collectors.blocks.catchup import catch_up, live_pace
from app.core.errors import ChainUnavailable, QualityError, RuntimeUnsupported
from app.database.models import SystemHealth
from app.database.partitions import ensure_block_span

MAX_GAP = 30
HEARTBEAT_SECONDS = 30


async def serve(
    settings: Settings,
    *,
    seconds: float | None = None,
    stop_after: int | None = None,
    on_committed=None,
    reader=None,
    catch_up_first: bool = True,
) -> int:
    """Collect finalized blocks. `seconds` bounds a soak. The chain client never submits.

    A start, or a header more than MAX_GAP above the checkpoint, first fills the gap from the
    checkpoint to the head. Cancellation stops between awaits: a block is committed whole or not at all.
    """
    before = asyncio.all_tasks()
    reader = reader or SdkChainReader(settings.chain)
    await reader.connect()
    engine = create_engine(settings.database_url)
    committed = 0
    deadline = None if seconds is None else time.monotonic() + seconds
    subscription = None
    market = MarketStateReader(reader)
    heartbeat = Heartbeat()

    def beat(head: int) -> None:
        heartbeat.maybe_write(engine, head)

    from app.collectors.subnets.follow import DiscoverySchedule, discover_at_start, discover_if_due

    schedule = DiscoverySchedule()

    async def after_commit(bundles) -> None:
        await discover_if_due(reader, engine, bundles, schedule)

    try:
        try:
            await discover_at_start(reader, engine, schedule)
        except Exception as exc:
            logging.getLogger("btis.collectors").warning("subnet discovery skipped: %s", type(exc).__name__)
        pace = live_pace(settings.collection)
        if catch_up_first:
            await _guarded(
                engine,
                lambda: catch_up(
                    reader, engine, market, progress=beat, after_commit=after_commit, on_stored=_on_stored(settings), **pace
                ),
                reader,
            )
        block_time = await reader.block_time()
        subscription = _headers(reader)
        from app.blockchain.adaptation import refresh_stored_decoders

        while deadline is None or time.monotonic() < deadline:
            refresh_stored_decoders(engine)
            try:
                header = await next_header(
                    subscription,
                    lambda: _poll(reader),
                    3 * block_time,
                )
            except ChainUnavailable as exc:
                heartbeat.write(engine, None, connected=False, error=exc)
                raise
            if header is None:
                continue
            if _missing(engine, header.number) > MAX_GAP:
                await _guarded(
                    engine,
                    lambda: catch_up(
                        reader, engine, market, progress=beat, after_commit=after_commit, on_stored=_on_stored(settings), **pace
                    ),
                    reader,
                )
                continue
            bundle, bundles = await _guarded(engine, lambda: _bundles(reader, engine, header, market), reader)
            with Session(engine) as session:
                heights = [bundle.number]
                if bundles:
                    heights.extend(bundles)
                ensure_block_span(session.connection(), min(heights), max(heights) + 1)
                ingest(session, bundle, bundles=bundles)
                session.commit()
            _stored(settings, engine, [bundle.number, *([] if not bundles else bundles)])
            committed += 1
            heartbeat.maybe_write(engine, header.number)
            filled = [bundles[number] for number in sorted(bundles) if number < bundle.number] if bundles else []
            await after_commit([*filled, bundle])
            if on_committed is not None:
                await on_committed(reader, engine, bundle)
            if stop_after is not None and committed >= stop_after:
                break
        return committed
    finally:
        if subscription is not None:
            await subscription.aclose()
        await reader.close()
        engine.dispose()
        await cancel_spawned(before)


async def cancel_spawned(before: set[asyncio.Task]) -> None:
    """Cancel the tasks started since `before`, such as the client's readers. Callers' tasks are kept."""
    current = asyncio.current_task()
    pending = [task for task in asyncio.all_tasks() - before if task is not current and not task.done()]
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


async def _bundles(reader, engine, header: Header, market: MarketStateReader):
    bundle = await assemble(reader, header, market)
    return bundle, await _gap_bundles(reader, engine, bundle, market)


async def _guarded(engine, start, reader=None):
    """Record a runtime rejection before it stops the process.

    `start` builds a new attempt. A spec whose read set matches the seeded decoder is bound
    once, and only then is `start` called again. The first attempt is not awaited twice.
    """
    try:
        return await start()
    except RuntimeUnsupported as exc:
        if reader is None or not await _accepted(reader, engine, exc):
            with Session(engine) as session:
                record_unsupported(session, exc)
                session.commit()
            raise
        try:
            return await start()
        except Exception as retry_exc:
            _note_retry_failure(engine, retry_exc)
            raise


async def _accepted(reader, engine, exc: RuntimeUnsupported) -> bool:
    from app.blockchain.adaptation import maybe_accept_runtime

    try:
        return bool(await maybe_accept_runtime(reader, engine, exc))
    except ChainUnavailable:
        raise


def _note_retry_failure(engine, exc: BaseException) -> None:
    """Keep the retry error. A health-row failure must not replace it."""
    try:
        with Session(engine) as session:
            record_retry_failure(session, exc)
            session.commit()
    except Exception:
        return


def _on_stored(settings):
    def store(engine, number) -> None:
        _stored(settings, engine, [number])

    return store


def _stored(settings, engine, numbers) -> None:
    """Feature store update. The intake flag off returns before Redis is opened."""
    try:
        from app.realtime.sync import maybe_intake

        maybe_intake(engine, settings, numbers, arrived_at=time.time())
    except Exception as exc:
        logging.getLogger("btis.collectors").warning("realtime intake skipped: %s", type(exc).__name__)


def _missing(engine, number: int) -> int:
    with Session(engine) as session:
        last_block, _last_hash = checkpoint(session)
    return 0 if last_block is None else number - last_block - 1


class Heartbeat:
    """A `system_health` row for the live process at most every HEARTBEAT_SECONDS."""

    def __init__(self, interval: float = HEARTBEAT_SECONDS, clock=time.monotonic) -> None:
        self._interval = interval
        self._clock = clock
        self._last: float | None = None

    def maybe_write(self, engine, finalized: int) -> bool:
        now = self._clock()
        if self._last is not None and now - self._last < self._interval:
            return False
        self.write(engine, finalized)
        return True

    def write(self, engine, finalized: int | None, *, connected: bool = True, error: BaseException | None = None) -> None:
        self._last = self._clock()
        with Session(engine) as session:
            last_block, _last_hash = checkpoint(session)
            lag = None if finalized is None or last_block is None else max(finalized - last_block, 0)
            session.add(
                SystemHealth(
                    process="live",
                    sampled_at=datetime.now(timezone.utc),
                    chain_connected=connected,
                    finalized_height=finalized,
                    committed_height=last_block,
                    lag_blocks=lag,
                    database_ok=True,
                    last_error=None if error is None else f"{type(error).__name__}: {error}"[:500],
                )
            )
            session.commit()


def record_retry_failure(session: Session, exc: BaseException, *, process: str = "live") -> SystemHealth:
    """One health sample for an attempt that failed after a spec was accepted. The caller commits."""
    last_block, _last_hash = checkpoint(session)
    row = SystemHealth(
        process=process,
        sampled_at=datetime.now(timezone.utc),
        chain_connected=True,
        committed_height=last_block,
        database_ok=True,
        last_error=f"{type(exc).__name__}: {exc}"[:500],
    )
    session.add(row)
    session.flush()
    return row


def record_unsupported(session: Session, exc: RuntimeUnsupported, *, process: str = "live") -> SystemHealth:
    """One health sample naming the rejected block. No block row is written. The caller commits."""
    last_block, _last_hash = checkpoint(session)
    row = SystemHealth(
        process=process,
        sampled_at=datetime.now(timezone.utc),
        chain_connected=True,
        committed_height=last_block,
        database_ok=True,
        last_error=f"RuntimeUnsupported: {exc}"[:500],
    )
    session.add(row)
    session.flush()
    return row


async def _gap_bundles(
    reader: SdkChainReader, engine, bundle: BlockBundle, market: MarketStateReader | None = None
) -> dict | None:
    with Session(engine) as session:
        last_block, _last_hash = checkpoint(session)
    if last_block is None or bundle.number <= last_block + 1:
        return None
    missing = bundle.number - last_block - 1
    if missing > MAX_GAP:
        raise QualityError(f"gap of {missing} blocks is larger than {MAX_GAP}")
    bundles = {}
    for height in range(last_block + 1, bundle.number):
        bundles[height] = await assemble(reader, Header(height, "", None), market)
    return bundles


async def assemble(
    reader: SdkChainReader, header: Header, market: MarketStateReader | None = None
) -> BlockBundle:
    label = await reader.executing_spec(header.number)
    try:
        runtime_profile(label.spec_version, label.spec_name)
    except RuntimeUnsupported as exc:
        raise RuntimeUnsupported(f"block {header.number}: {exc}") from exc
    spec_version = label.spec_version
    raw = await reader.block(header.number)
    events = normalize_events(await reader.events(header.number))
    extrinsics = normalize_extrinsics(raw.get("extrinsics") or [], events)
    market = market or MarketStateReader(reader)
    infos = [
        info
        for info in await market.dynamic_info_all(header.number)
        if isinstance(info, dict) and "netuid" in info
    ]
    netuids = [int(info["netuid"]) for info in infos]
    try:
        prices = await market.alpha_prices_rao(header.number)
    except RuntimeUnsupported:
        prices = {}
    try:
        fees = await market.fee_rates(netuids, header.number, spec_version)
    except RuntimeUnsupported:
        fees = {}
    pools = [
        PoolView(
            netuid=int(info["netuid"]),
            dynamic_info=json_safe(info),
            spot_price_rao=prices.get(int(info["netuid"])),
            fee_rate=fees.get(int(info["netuid"])),
        )
        for info in infos
    ]
    stamp = raw.get("timestamp_ms")
    if stamp is None:
        raise QualityError(f"block {header.number} has no timestamp")
    when = datetime.fromtimestamp(int(stamp) / 1000, tz=timezone.utc)
    return BlockBundle(
        number=int(raw["number"]),
        block_hash=str(raw["hash"]),
        parent_hash=str(raw.get("parentHash") or header.parent_hash),
        block_time=when,
        spec_version=spec_version,
        extrinsics=extrinsics,
        events=events,
        pools=pools,
        state_root=raw.get("stateRoot"),
        extrinsics_root=raw.get("extrinsicsRoot"),
        spec_name=label.spec_name,
    )


async def _headers(reader: SdkChainReader):
    async for raw in reader.finalized_headers():
        yield Header(
            number=int(raw["number"]),
            parent_hash=str(raw.get("parent_hash") or ""),
            block_hash=raw.get("hash"),
        )


async def _poll(reader: SdkChainReader) -> Header:
    height = await reader.finalized_height()
    raw = await reader.block(height)
    return Header(
        number=int(raw["number"]),
        parent_hash=str(raw.get("parentHash") or ""),
        block_hash=raw.get("hash"),
    )
