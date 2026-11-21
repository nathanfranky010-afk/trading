"""Run the finalized collector until the task is cancelled."""

from __future__ import annotations

import asyncio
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
from app.core.errors import QualityError, RuntimeUnsupported
from app.database.models import SystemHealth
from app.database.partitions import ensure_block_span

MAX_GAP = 30


async def serve(
    settings: Settings,
    *,
    seconds: float | None = None,
    stop_after: int | None = None,
    on_committed=None,
) -> int:
    """Collect finalized blocks. `seconds` bounds a soak. The chain client never submits."""
    reader = SdkChainReader(settings.chain)
    await reader.connect()
    engine = create_engine(settings.database_url)
    committed = 0
    deadline = None if seconds is None else time.monotonic() + seconds
    subscription = None
    market = MarketStateReader(reader)
    try:
        block_time = await reader.block_time()
        subscription = _headers(reader)
        while deadline is None or time.monotonic() < deadline:
            header = await next_header(
                subscription,
                lambda: _poll(reader),
                3 * block_time,
            )
            if header is None:
                continue
            try:
                bundle = await assemble(reader, header, market)
                bundles = await _gap_bundles(reader, engine, bundle, market)
            except RuntimeUnsupported as exc:
                with Session(engine) as session:
                    record_unsupported(session, exc)
                    session.commit()
                raise
            with Session(engine) as session:
                heights = [bundle.number]
                if bundles:
                    heights.extend(bundles)
                ensure_block_span(session.connection(), min(heights), max(heights) + 1)
                ingest(session, bundle, bundles=bundles)
                session.commit()
            committed += 1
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
        current = asyncio.current_task()
        pending = [task for task in asyncio.all_tasks() if task is not current and not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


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
