"""Load a stored range into simulation inputs. Every value comes from a row at or before its decision block."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import MODEL_VERSION, StoredQuote, accepted_specs
from app.backtesting.validation.preflight import BlockSample, HistorySample, LifecycleSample, PoolSample, PreflightFailure, preflight
from app.config.settings import DURATION_SECONDS
from app.database.models import (
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    LiquidityEstimate,
    MarketCandle,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)
from app.strategy.contracts import CandleBar, PortfolioSnapshot, StrategyContext
from app.strategy.publish import INGESTION_STREAM, pool_context

DATASET_VERSION = "btbs-warehouse-v1"
QUOTE_MODEL = "btas-liquidity-v1"


@dataclass(frozen=True)
class RunSpec:
    strategy: str
    config: dict
    netuids: tuple[int, ...]
    from_block: int
    to_block: int
    capital_rao: int
    order_size_rao: int
    seed: int = 0


@dataclass(frozen=True)
class DecisionPoint:
    """The first stored block at or after a bar end. Bars ending by then are closed."""

    block_number: int
    block_time: datetime
    bar_end: datetime


@dataclass
class Window:
    spec: RunSpec
    interval: str
    history_bars: int
    blocks: dict[int, Block] = field(default_factory=dict)
    lifecycles: dict[int, SubnetLifecycle] = field(default_factory=dict)
    pools: dict[tuple[int, int], SubnetPoolSnapshot] = field(default_factory=dict)
    closes: dict[int, list[tuple[datetime, MarketCandle]]] = field(default_factory=dict)
    flows: dict[int, dict[datetime, CapitalFlow]] = field(default_factory=dict)
    points: tuple[DecisionPoint, ...] = ()
    codes: tuple[str, ...] = ()
    coverage: dict = field(default_factory=dict)
    checksum: str = ""
    specs: tuple[int, ...] = ()

    @property
    def bar(self) -> timedelta:
        return timedelta(seconds=DURATION_SECONDS[self.interval])

    def lifecycle_ids(self) -> list[int]:
        return [row.id for row in sorted(self.lifecycles.values(), key=lambda row: row.netuid)]

    def pool(self, lifecycle_id: int, block_number: int) -> SubnetPoolSnapshot | None:
        return self.pools.get((lifecycle_id, block_number))

    def spot(self, lifecycle_id: int, block_number: int) -> int | None:
        row = self.pool(lifecycle_id, block_number)
        return None if row is None or row.spot_price_rao is None else int(row.spot_price_rao)

    def context(self, lifecycle_id: int, point: DecisionPoint, config_hash: str, holdings: dict[int, int]) -> StrategyContext | None:
        lifecycle = self.lifecycles[lifecycle_id]
        block = self.blocks.get(point.block_number)
        pool = self.pool(lifecycle_id, point.block_number)
        if block is None or pool is None:
            return None
        bars = self._bars(lifecycle_id, point)
        closes = tuple(None if candle is None or candle.close_price_rao is None else int(candle.close_price_rao) for _start, candle in bars)
        volumes = tuple(self._volume(lifecycle_id, start) for start, _candle in bars)
        last = self.flows.get(lifecycle_id, {}).get(bars[-1][0]) if bars else None
        candles = tuple(
            CandleBar(
                "spot_state",
                None if candle is None or candle.high_price_rao is None else int(candle.high_price_rao),
                None if candle is None or candle.low_price_rao is None else int(candle.low_price_rao),
                close,
                volume,
                block_number=point.block_number,
            )
            for (_start, candle), close, volume in zip(bars, closes, volumes)
        )
        base = pool_context(lifecycle, block, pool, config_hash)
        return replace(
            base,
            portfolio=PortfolioSnapshot(synthetic=True, observed=True, alpha_rao_by_lifecycle=dict(holdings)),
            input_version=DATASET_VERSION,
            history_bars=len(bars),
            closes_rao=closes,
            volumes_rao=volumes,
            net_flow_rao=None if last is None or last.user_net_tao_rao is None else int(last.user_net_tao_rao),
            candles=candles,
            evaluation_interval=self.interval,
        )

    def _bars(self, lifecycle_id: int, point: DecisionPoint) -> list[tuple[datetime, MarketCandle | None]]:
        """Closed bars, oldest first, with a missing bucket kept as None. History starts at the first stored bar."""
        rows = self.closes.get(lifecycle_id, [])
        closed = [(start, candle) for start, candle in rows if start + self.bar <= point.block_time]
        if not closed:
            return []
        by_start = dict(closed)
        last = closed[-1][0]
        first = max(closed[0][0], last - self.bar * (self.history_bars - 1))
        grid: list[tuple[datetime, MarketCandle | None]] = []
        start = first
        while start <= last:
            grid.append((start, by_start.get(start)))
            start += self.bar
        return grid

    def _volume(self, lifecycle_id: int, start: datetime) -> int | None:
        row = self.flows.get(lifecycle_id, {}).get(start)
        if row is None or row.user_buy_tao_rao is None or row.user_sell_tao_rao is None:
            return None
        return int(row.user_buy_tao_rao) + int(row.user_sell_tao_rao)


def load(session: Session, spec: RunSpec, *, interval: str, history_bars: int) -> Window:
    """Read the range. Problems become stable codes on the window; nothing is filled in."""
    window = Window(spec, interval, history_bars)
    codes: list[str] = []
    if spec.from_block > spec.to_block:
        window.codes = ("reversed_range",)
        return window
    ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if ingestion is None or ingestion.last_block is None:
        codes.append("no_ingestion_checkpoint")
    elif spec.to_block > ingestion.last_block:
        codes.append("beyond_ingestion")
    blocks = list(
        session.scalars(
            select(Block).where(Block.block_number.between(spec.from_block, spec.to_block)).order_by(Block.block_number)
        )
    )
    window.blocks = {row.block_number: row for row in blocks}
    if not blocks or blocks[0].block_number != spec.from_block or blocks[-1].block_number != spec.to_block:
        codes.append("range_not_stored")
    for netuid in spec.netuids:
        lifecycle = _lifecycle(session, netuid, spec.from_block, spec.to_block)
        if lifecycle is None:
            codes.append(f"no_lifecycle:{netuid}")
        elif lifecycle.market_kind != "alpha_amm":
            codes.append(f"root_not_amm:{netuid}")
        else:
            window.lifecycles[lifecycle.id] = lifecycle
    ids = list(window.lifecycles)
    if ids:
        for row in session.scalars(
            select(SubnetPoolSnapshot).where(
                SubnetPoolSnapshot.lifecycle_id.in_(ids),
                SubnetPoolSnapshot.block_number.between(spec.from_block, spec.to_block),
            )
        ):
            window.pools[(row.lifecycle_id, row.block_number)] = row
    if blocks:
        last_time = blocks[-1].block_time
        for row in session.scalars(
            select(MarketCandle)
            .where(
                MarketCandle.candle_basis == "spot_state",
                MarketCandle.interval == interval,
                MarketCandle.lifecycle_id.in_(ids or [-1]),
                MarketCandle.bucket_start + window.bar <= last_time,
            )
            .order_by(MarketCandle.lifecycle_id, MarketCandle.bucket_start)
        ):
            window.closes.setdefault(row.lifecycle_id, []).append((row.bucket_start, row))
        for row in session.scalars(
            select(CapitalFlow).where(
                CapitalFlow.interval == interval,
                CapitalFlow.lifecycle_id.in_(ids or [-1]),
                CapitalFlow.bucket_start + window.bar <= last_time,
            )
        ):
            window.flows.setdefault(row.lifecycle_id, {})[row.bucket_start] = row
    window.points = decision_points(blocks, window.bar)
    if blocks and not window.points:
        codes.append("no_decision_points")
    window.specs = tuple(sorted({row.spec_version for row in blocks if row.spec_version is not None}))
    report_codes, cells = _preflight(window)
    codes.extend(report_codes)
    window.codes = tuple(dict.fromkeys(codes))
    window.coverage = {
        "blocks": len(blocks),
        "lifecycles": {str(row.netuid): row.id for row in window.lifecycles.values()},
        "pool_rows": len(window.pools),
        "spot_bars": {str(key): len(value) for key, value in window.closes.items()},
        "flow_bars": {str(key): len(value) for key, value in window.flows.items()},
        "decision_points": len(window.points),
        "specs": list(window.specs),
        "cells": cells,
    }
    window.checksum = _checksum(window)
    return window


def decision_points(blocks: list[Block], bar: timedelta) -> tuple[DecisionPoint, ...]:
    """One point per bar end inside the range: the first block whose time is at or after that end."""
    if not blocks:
        return ()
    seconds = int(bar.total_seconds())
    start = blocks[0].block_time
    epoch = int(start.timestamp())
    end = datetime.fromtimestamp(((epoch // seconds) + 1) * seconds, tz=start.tzinfo)
    points: list[DecisionPoint] = []
    index = 0
    while index < len(blocks):
        while index < len(blocks) and blocks[index].block_time < end:
            index += 1
        if index == len(blocks):
            break
        block = blocks[index]
        if not points or points[-1].block_number != block.block_number:
            points.append(DecisionPoint(block.block_number, block.block_time, end))
        end += bar
    return tuple(points)


def stored_quotes(session: Session, lifecycle_ids: list[int], from_block: int, to_block: int) -> dict[tuple[int, int, str, int], StoredQuote]:
    quotes: dict[tuple[int, int, str, int], StoredQuote] = {}
    if not lifecycle_ids:
        return quotes
    for row in session.scalars(
        select(LiquidityEstimate).where(
            LiquidityEstimate.lifecycle_id.in_(lifecycle_ids),
            LiquidityEstimate.block_number.between(from_block, to_block),
            LiquidityEstimate.model_version == QUOTE_MODEL,
        )
    ):
        key = (row.lifecycle_id, row.block_number, row.direction, int(row.size_rao))
        quotes[key] = StoredQuote(
            row.lifecycle_id,
            row.block_number,
            row.direction,
            int(row.size_rao),
            None if row.output_rao is None else int(row.output_rao),
            None if row.fee_rao is None else int(row.fee_rao),
        )
    return quotes


def run_key(spec: RunSpec, *, strategy_version: str, config_hash: str, settings_snapshot: dict, checksum: str) -> str:
    payload = {
        "strategy": spec.strategy,
        "strategy_version": strategy_version,
        "config_hash": config_hash,
        "netuids": sorted(spec.netuids),
        "from_block": spec.from_block,
        "to_block": spec.to_block,
        "capital_rao": spec.capital_rao,
        "order_size_rao": spec.order_size_rao,
        "seed": spec.seed,
        "settings": settings_snapshot,
        "execution_model": MODEL_VERSION,
        "dataset": DATASET_VERSION,
        "checksum": checksum,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _lifecycle(session: Session, netuid: int, from_block: int, to_block: int) -> SubnetLifecycle | None:
    rows = session.scalars(
        select(SubnetLifecycle)
        .where(
            SubnetLifecycle.netuid == netuid,
            SubnetLifecycle.registered_at_block <= from_block,
            (SubnetLifecycle.ended_block.is_(None)) | (SubnetLifecycle.ended_block >= to_block),
        )
        .order_by(SubnetLifecycle.registered_at_block.desc())
    )
    return rows.first()


def _preflight(window: Window) -> tuple[list[str], list[dict]]:
    sample = HistorySample(
        blocks=tuple(
            BlockSample(row.block_number, row.block_hash, row.parent_hash, row.block_time, row.spec_version, True)
            for row in window.blocks.values()
        ),
        lifecycles=tuple(
            LifecycleSample(row.id, row.netuid, row.registered_at_block, row.ended_block, row.market_kind)
            for row in window.lifecycles.values()
        ),
        pools=tuple(
            PoolSample(
                row.block_number,
                row.lifecycle_id,
                None if row.tao_reserve_rao is None else int(row.tao_reserve_rao),
                None if row.alpha_reserve_rao is None else int(row.alpha_reserve_rao),
                None if row.spot_price_rao is None else int(row.spot_price_rao),
                row.fee_rate,
            )
            for row in window.pools.values()
        ),
    )
    if not sample.blocks:
        return [], []
    try:
        report = preflight(sample, "strict", accepted_specs())
    except PreflightFailure as failure:
        return list(failure.codes), []
    return [], [cell.__dict__ for cell in report.cells]


def _checksum(window: Window) -> str:
    digest = hashlib.sha256()
    for number in sorted(window.blocks):
        digest.update(f"{number}:{window.blocks[number].block_hash};".encode())
    for lifecycle_id in sorted(window.lifecycles):
        bars = window.closes.get(lifecycle_id, [])
        flows = window.flows.get(lifecycle_id, {})
        digest.update(f"L{lifecycle_id}:{len(bars)}:{len(flows)};".encode())
        for start, candle in bars:
            digest.update(f"{start.isoformat()}={candle.close_price_rao};".encode())
        for start in sorted(flows):
            row = flows[start]
            digest.update(f"{start.isoformat()}={row.user_net_tao_rao},{row.user_buy_tao_rao},{row.user_sell_tao_rao};".encode())
    digest.update(f"pools:{len(window.pools)}".encode())
    return digest.hexdigest()
