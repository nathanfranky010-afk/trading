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


def spot_order(rows: list[tuple[int, int, Decimal]]) -> list[int]:
    """Lifecycle ids, largest absolute spot change first. A tie keeps the lower netuid, then the lower id."""
    ordered = sorted(rows, key=lambda row: (-row[2], row[1], row[0]))
    return [row[0] for row in ordered]


def _charts(session: Session, blocks: list[Block]) -> str:
    if len(blocks) < 2:
        return '<p class="muted">Fewer than two stored live blocks, so there is no line yet.</p>'
    heights = [block.block_number for block in blocks]
    return _spot_charts(session, heights) + _classified(session, blocks, heights) + _collector(session, blocks, heights)


def _board(title: str, body: str, note: str = "") -> str:
    hint = f'<p class="note">{html.escape(note)}</p>' if note else ""
    return f'<div class="board"><h3>{html.escape(title)}</h3>{hint}{body}</div>'


def _spark(title: str, points: list[Decimal | None], value: str, meta: str) -> str:
    chart = series_svg(points)
    if not chart:
        return (
            f'<article class="spark"><header><b>{html.escape(title)}</b></header>'
            '<p class="muted">Fewer than two stored values.</p></article>'
        )
    return (
        f'<article class="spark"><header><b>{html.escape(title)}</b><span>{value}</span></header>'
        f'{chart}<p class="meta">{meta}</p></article>'
    )


def _count_card(title: str, points: list[Decimal | None]) -> str:
    observed = [point for point in points if point is not None]
    if len(observed) < 2:
        return _spark(title, points, "", "")
    return _spark(
        title,
        points,
        number(int(observed[-1])),
        f"Low {number(int(min(observed)))} · high {number(int(max(observed)))}",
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
    cards = []
    for name in STAKE_EVENTS:
        values: dict[int, int | None] = {}
        for block in blocks:
            if block.event_count is None:
                values[block.block_number] = None
            else:
                values[block.block_number] = counts.get((block.block_number, name), 0)
        cards.append(_count_card(name, observed_series(heights, values)))
    return "".join(cards)


def _collector(session: Session, blocks: list[Block], heights: list[int]) -> str:
    events = {block.block_number: block.event_count for block in blocks}
    extrinsics = {block.block_number: block.extrinsic_count for block in blocks}
    cards = (
        _count_card("Events stored", observed_series(heights, events))
        + _count_card("Extrinsics stored", observed_series(heights, extrinsics))
        + _stake_charts(session, blocks, heights)
    )
    return _board("Collector", f'<div class="sparks">{cards}</div>')


def _spot_charts(session: Session, heights: list[int]) -> str:
    rows = list(
        session.scalars(
            select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.block_number.in_(heights))
        )
    )
    title = "Spot price (TAO per alpha)"
    if not rows:
        open_lifecycles = session.scalar(
            select(func.count()).select_from(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None))
        )
        if not open_lifecycles:
            detail = "No subnet lifecycle is open, so pool spot prices were not stored with these blocks."
        else:
            detail = "No spot price is stored on these blocks."
        return _board(title, f'<p class="muted">{html.escape(detail)}</p>')
    lifecycles = {
        row.id: row
        for row in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.id.in_({row.lifecycle_id for row in rows})))
    }
    names = {row.netuid: row.name for row in session.scalars(select(Subnet))}
    by_lifecycle: dict[int, dict[int, Decimal | None]] = {}
    for row in rows:
        by_lifecycle.setdefault(row.lifecycle_id, {})[row.block_number] = row.spot_price_rao
    ranked: list[tuple[int, int, Decimal]] = []
    series: dict[int, tuple[list[Decimal | None], list[Decimal]]] = {}
    for lifecycle_id, values in by_lifecycle.items():
        points = observed_series(heights, {height: values.get(height) for height in heights})
        observed = [point for point in points if point is not None]
        if len(observed) < 2:
            continue
        lifecycle = lifecycles.get(lifecycle_id)
        netuid = lifecycle.netuid if lifecycle is not None else lifecycle_id
        ranked.append((lifecycle_id, netuid, abs(observed[-1] - observed[0])))
        series[lifecycle_id] = (points, observed)
    ordered = spot_order(ranked)
    if not ordered:
        return _board(title, '<p class="muted">Fewer than two stored spots for every subnet on these blocks.</p>')
    shown = ordered[:SPOT_CHARTS]
    note = "Largest change from the first stored spot on this window to the last. The reserve ratio is not this price."
    if len(ordered) > len(shown):
        note = (
            f"Largest change from the first stored spot on this window to the last. "
            f"{number(len(ordered) - len(shown))} other netuids also have two stored spots. "
            "The reserve ratio is not this price."
        )
    cards = []
    for lifecycle_id in shown:
        lifecycle = lifecycles.get(lifecycle_id)
        label = f"lifecycle {lifecycle_id}" if lifecycle is None else f"netuid {lifecycle.netuid}"
        if lifecycle is not None and lifecycle.market_kind == "root":
            label += " · root"
        elif lifecycle is not None and names.get(lifecycle.netuid):
            label += f" · {names[lifecycle.netuid]}"
        points, observed = series[lifecycle_id]
        cards.append(
            _spark(
                label,
                points,
                tao(observed[-1]),
                f"Low {tao(min(observed))} · high {tao(max(observed))} · {_move(observed[0], observed[-1])}",
            )
        )
    return _board(title, f'<div class="sparks">{"".join(cards)}</div>', note)


def _classified(session: Session, blocks: list[Block], heights: list[int]) -> str:
    """Trades and candles the market pass stored on this live window. Keys stay off the page."""
    trades = list(
        session.scalars(
            select(MarketTransaction)
            .where(MarketTransaction.block_number.in_(heights))
            .order_by(MarketTransaction.block_number, MarketTransaction.event_index)
        )
    )
    title = "Classified trades"
    if not trades:
        return _board(
            title,
            '<p class="muted">No classified trade is stored on these blocks. '
            "Regime, correlation, and score passes stay unread: their lookback is longer than this contiguous live range.</p>",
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
    buy_points = observed_series(heights, buys)
    sell_points = observed_series(heights, sells)
    cards = (
        '<div class="sparks">'
        + _tao_card("Alpha buy", buy_points, list(buys.values()))
        + _tao_card("Alpha sell", sell_points, list(sells.values()))
        + "</div>"
    )
    body = (
        f"<p>{summary}. 5-minute spot candles with a close: {number(int(candles or 0))}. "
        f"Capital-flow rows: {number(int(flows or 0))}. "
        "Regime, correlation, and score passes stay unread: their lookback is longer than this contiguous live range.</p>"
        + cards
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
    return _board(
        title,
        body
        + table(
            ["Block", "Netuid", "Type", "TAO", "Alpha", "Spot"],
            recent,
            numeric={0, 1, 3, 4, 5},
        ),
    )


def _tao_card(title: str, points: list[Decimal | None], amounts: list[Decimal]) -> str:
    if len(amounts) < 2:
        return _spark(title, points, "", "")
    return _spark(
        title,
        points,
        tao(amounts[-1]),
        f"Low {tao(min(amounts))} · high {tao(max(amounts))} TAO on a block",
    )


def _move(first: Decimal, last: Decimal) -> str:
    change = last - first
    if change == 0:
        return "unchanged from the first spot"
    direction = "higher" if change > 0 else "lower"
    return f"{tao(abs(change))} {direction} than the first spot"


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
    return _board(
        "Latest stored blocks",
        table(
            ["Block", "Chain time", "Spec", "Events", "Extrinsics"],
            rows,
            numeric={0, 2, 3, 4},
        ),
    )
