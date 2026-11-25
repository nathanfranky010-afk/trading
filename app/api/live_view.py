"""Charts of the blocks the live collector has stored. This module only reads."""

from __future__ import annotations

import html
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import INGESTION
from app.api.layout import number, section, series_svg, table, tao, text, when
from app.database.models import (
    Block,
    BlockchainEvent,
    CapitalFlow,
    CollectionCheckpoint,
    MarketCandle,
    MarketTransaction,
    Subnet,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)

# One finalized block is 12 seconds. The home page reloads on that interval.
REFRESH_SECONDS = 12
# The chart shows the newest stored live blocks. Older live blocks stay in the database.
WINDOW = 120
STAKE_EVENTS = ("AutoStakeAdded", "StakeAdded", "StakeRemoved")
SPOT_CHARTS = 8


def observed_series(heights: list[int], values: dict[int, int | Decimal | None]) -> list[Decimal | None]:
    """One point per stored height. A break in the heights inserts a gap. A missing value stays missing."""
    points: list[Decimal | None] = []
    previous: int | None = None
    for height in heights:
        if previous is not None and height != previous + 1:
            points.append(None)
        raw = values.get(height)
        points.append(None if raw is None else Decimal(raw))
        previous = height
    return points


def live_section(session: Session) -> str:
    """The live checkpoint and the stored series behind it."""
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    if ingestion is None or ingestion.last_block is None:
        return section("Live collection", "<p>Data not yet collected.</p>")
    blocks = list(
        session.scalars(
            select(Block).where(Block.source == "live").order_by(Block.block_number.desc()).limit(WINDOW)
        )
    )
    blocks.reverse()
    stored = session.scalar(select(func.count()).select_from(Block).where(Block.source == "live")) or 0
    earlier = session.scalar(select(func.max(Block.block_number)).where(Block.source == "backfill"))
    head = session.get(Block, ingestion.last_block)
    return section(
        "Live collection",
        _status(ingestion, head, stored, earlier, blocks) + _charts(session, blocks) + _recent(blocks),
        "Each point is one stored live block, oldest at the left. A missing block breaks the line and is not drawn as zero.",
    )


def _status(ingestion: CollectionCheckpoint, head: Block | None, stored: int, earlier: int | None, blocks: list[Block]) -> str:
    stamp = head.block_time if head is not None else ingestion.updated_at
    spec = text(ingestion.spec_version) if ingestion.spec_version is not None else "withheld"
    window = ""
    if stored > len(blocks) and blocks:
        window = f" The chart shows the latest {number(len(blocks))}."
    gap = ""
    if earlier is not None and blocks and blocks[0].block_number > earlier + 1:
        gap = (
            f"<p>Earlier stored blocks end at {number(earlier)}. "
            f"Live blocks in this chart start at {number(blocks[0].block_number)}. "
            "The heights between them are not stored and are not on this chart.</p>"
        )
    return (
        "<p>The live collector is writing finalized blocks. "
        f"Stored through block {number(ingestion.last_block)}, spec {spec}, {when(stamp)}. "
        f"{number(int(stored))} live blocks are stored.{window} "
        f"This page reloads every {number(REFRESH_SECONDS)} seconds.</p>"
        + gap
        + '<div class="summary">'
        f'<div class="stat"><b>{number(ingestion.last_block)}</b><span>Latest collected block</span></div>'
        f'<div class="stat"><b>{spec}</b><span>Runtime spec</span></div>'
        f'<div class="stat"><b>{number(int(stored))}</b><span>Stored live blocks</span></div>'
        f'<div class="stat"><b>{when(stamp)}</b><span>Chain time</span></div>'
        "</div>"
    )


def _charts(session: Session, blocks: list[Block]) -> str:
    if len(blocks) < 2:
        return '<p class="muted">Fewer than two stored live blocks, so there is no line yet.</p>'
    heights = [block.block_number for block in blocks]
    events = {block.block_number: block.event_count for block in blocks}
    extrinsics = {block.block_number: block.extrinsic_count for block in blocks}
    body = _count_chart("Events stored", observed_series(heights, events), "events")
    body += _count_chart("Extrinsics stored", observed_series(heights, extrinsics), "extrinsics")
    body += _stake_charts(session, blocks, heights)
    body += _spot_charts(session, heights)
    body += _classified(session, blocks, heights)
    return body


def _count_chart(title: str, points: list[Decimal | None], unit: str) -> str:
    return f"<h3>{html.escape(title)}</h3>" + series_svg(points) + _count_caption(points, unit)


def _count_caption(points: list[Decimal | None], unit: str) -> str:
    observed = [point for point in points if point is not None]
    if len(observed) < 2:
        return '<p class="muted">Fewer than two stored values.</p>'
    return (
        f'<p class="note">Low {number(int(min(observed)))} · high {number(int(max(observed)))} · '
        f"latest {number(int(observed[-1]))} {html.escape(unit)}.</p>"
    )


def _stake_charts(session: Session, blocks: list[Block], heights: list[int]) -> str:
    counts: dict[tuple[int, str], int] = {}
    rows = session.scalars(
        select(BlockchainEvent).where(
            BlockchainEvent.block_number.in_(heights),
            BlockchainEvent.module == "SubtensorModule",
            BlockchainEvent.event_name.in_(STAKE_EVENTS),
        )
    )
    for event in rows:
        key = (event.block_number, event.event_name)
        counts[key] = counts.get(key, 0) + 1
    parts = ["<h3>Stake events stored</h3>"]
    colors = {
        "AutoStakeAdded": "var(--accent)",
        "StakeAdded": "var(--ok)",
        "StakeRemoved": "var(--warn)",
    }
    for name in STAKE_EVENTS:
        values: dict[int, int | None] = {}
        for block in blocks:
            if block.event_count is None:
                values[block.block_number] = None
            else:
                values[block.block_number] = counts.get((block.block_number, name), 0)
        points = observed_series(heights, values)
        parts.append(f"<h3>{html.escape(name)}</h3>" + series_svg(points, color=colors[name]) + _count_caption(points, name))
    return "".join(parts)


def _spot_charts(session: Session, heights: list[int]) -> str:
    rows = list(
        session.scalars(
            select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.block_number.in_(heights))
        )
    )
    heading = "<h3>Spot price (TAO per alpha)</h3>"
    if not rows:
        open_lifecycles = session.scalar(
            select(func.count()).select_from(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None))
        )
        if not open_lifecycles:
            detail = "No subnet lifecycle is open, so pool spot prices were not stored with these blocks."
        else:
            detail = "No spot price is stored on these blocks."
        return heading + f'<p class="muted">{html.escape(detail)}</p>'
    lifecycles = {
        row.id: row
        for row in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.id.in_({row.lifecycle_id for row in rows})))
    }
    names = {row.netuid: row.name for row in session.scalars(select(Subnet))}
    by_lifecycle: dict[int, dict[int, Decimal | None]] = {}
    for row in rows:
        by_lifecycle.setdefault(row.lifecycle_id, {})[row.block_number] = row.spot_price_rao
    ready = []
    for lifecycle_id, values in by_lifecycle.items():
        observed = [value for value in values.values() if value is not None]
        if len(observed) >= 2:
            ready.append(lifecycle_id)
    ready.sort(key=lambda lifecycle_id: (lifecycles[lifecycle_id].netuid if lifecycle_id in lifecycles else lifecycle_id, lifecycle_id))
    if not ready:
        return heading + '<p class="muted">Fewer than two stored spots for every subnet on these blocks.</p>'
    shown = ready[:SPOT_CHARTS]
    parts = [heading]
    if len(ready) > len(shown):
        parts.append(
            f'<p class="note">Showing {number(len(shown))} netuids with at least two stored spots. '
            f"{number(len(ready) - len(shown))} others also have spots.</p>"
        )
    for lifecycle_id in shown:
        lifecycle = lifecycles.get(lifecycle_id)
        label = f"lifecycle {lifecycle_id}" if lifecycle is None else f"netuid {lifecycle.netuid}"
        if lifecycle is not None and lifecycle.market_kind == "root":
            label += " · root"
        elif lifecycle is not None and names.get(lifecycle.netuid):
            label += f" · {names[lifecycle.netuid]}"
        values = by_lifecycle[lifecycle_id]
        points = observed_series(heights, {height: values.get(height) for height in heights})
        observed = [point for point in points if point is not None]
        parts.append(
            f"<h3>{html.escape(label)}</h3>"
            + series_svg(points, color="var(--accent)")
            + (
                f'<p class="note">Low {tao(min(observed))} · high {tao(max(observed))} · '
                f"latest {tao(observed[-1])} TAO per alpha. The reserve ratio is not this price.</p>"
            )
        )
    return "".join(parts)


def _classified(session: Session, blocks: list[Block], heights: list[int]) -> str:
    """Trades and candles the market pass stored on this live window. Keys stay off the page."""
    trades = list(
        session.scalars(
            select(MarketTransaction)
            .where(MarketTransaction.block_number.in_(heights))
            .order_by(MarketTransaction.block_number, MarketTransaction.event_index)
        )
    )
    heading = "<h3>Classified trades</h3>"
    if not trades:
        return (
            heading
            + '<p class="muted">No classified trade is stored on these blocks. '
            "Regime, correlation, and score passes stay unread: their lookback is longer than this contiguous live range.</p>"
        )
    lifecycles = {
        row.id: row.netuid
        for row in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.id.in_({row.lifecycle_id for row in trades})))
    }
    buys = {height: Decimal(0) for height in heights}
    sells = {height: Decimal(0) for height in heights}
    counts: dict[str, int] = {}
    for trade in trades:
        counts[trade.tx_type] = counts.get(trade.tx_type, 0) + 1
        amount = trade.tao_rao
        if amount is None or trade.block_number not in buys:
            continue
        if trade.tx_type == "alpha_buy":
            buys[trade.block_number] += amount
        elif trade.tx_type == "alpha_sell":
            sells[trade.block_number] += amount
    candles = session.scalar(
        select(func.count())
        .select_from(MarketCandle)
        .where(
            MarketCandle.candle_basis == "spot_state",
            MarketCandle.interval == "5m",
            MarketCandle.close_price_rao.is_not(None),
        )
    )
    flows = session.scalar(select(func.count()).select_from(CapitalFlow))
    summary = " ".join(f"{html.escape(name)} {number(count)}" for name, count in sorted(counts.items()))
    body = (
        f"<p>{summary}. 5-minute spot candles with a close: {number(int(candles or 0))}. "
        f"Capital-flow rows: {number(int(flows or 0))}. "
        "Regime, correlation, and score passes stay unread: their lookback is longer than this contiguous live range.</p>"
        "<h3>Alpha buy TAO</h3>"
        + series_svg(observed_series(heights, buys), color="var(--ok)")
        + _tao_caption(list(buys.values()))
        + "<h3>Alpha sell TAO</h3>"
        + series_svg(observed_series(heights, sells), color="var(--warn)")
        + _tao_caption(list(sells.values()))
    )
    recent = [
        [
            number(trade.block_number),
            number(lifecycles.get(trade.lifecycle_id)),
            text(trade.tx_type),
            tao(trade.tao_rao),
            tao(trade.alpha_rao),
            tao(trade.spot_price_rao, missing="unavailable"),
        ]
        for trade in trades[-8:]
    ]
    return heading + body + table(
        ["Block", "Netuid", "Type", "TAO", "Alpha", "Spot"],
        recent,
        numeric={0, 1, 3, 4, 5},
    )


def _tao_caption(amounts: list[Decimal]) -> str:
    if len(amounts) < 2:
        return '<p class="muted">Fewer than two stored blocks.</p>'
    return (
        f'<p class="note">Low {tao(min(amounts))} · high {tao(max(amounts))} · '
        f"latest {tao(amounts[-1])} TAO on that block.</p>"
    )


def _recent(blocks: list[Block]) -> str:
    rows = [
        [
            number(block.block_number),
            when(block.block_time),
            text(block.spec_version),
            number(block.event_count),
            number(block.extrinsic_count),
        ]
        for block in reversed(blocks[-8:])
    ]
    if not rows:
        return ""
    return "<h3>Latest stored blocks</h3>" + table(
        ["Block", "Chain time", "Spec", "Events", "Extrinsics"],
        rows,
        numeric={0, 2, 3, 4},
    )
