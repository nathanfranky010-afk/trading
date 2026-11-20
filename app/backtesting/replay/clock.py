"""Deterministic replay clock. A missing block stays a gap, and the current bar stays hidden."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime

from app.backtesting.adapters.btss import BtssStrategyAdapter
from app.backtesting.domain.intents import OrderIntent
from app.backtesting.validation.preflight import BlockSample, LifecycleSample
from app.core.errors import ConfigError
from app.strategy.contracts import (
    CandleBar,
    FeatureSnapshot,
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    SubnetIdentity,
)


@dataclass(frozen=True)
class TimedEvent:
    block_number: int
    extrinsic_index: int
    event_index: int
    event_time: datetime
    observed_at: datetime | None
    available_at: datetime
    name: str


@dataclass(frozen=True)
class TimedBar:
    lifecycle_id: int
    block_number: int
    source: str
    event_time: datetime
    observed_at: datetime | None
    available_at: datetime


@dataclass(frozen=True)
class ClockSample:
    blocks: tuple[BlockSample, ...]
    events: tuple[TimedEvent, ...] = ()
    bars: tuple[TimedBar, ...] = ()
    features: tuple[FeatureSnapshot, ...] = ()
    lifecycles: tuple[LifecycleSample, ...] = ()
    until_block: int | None = None


@dataclass(frozen=True)
class ClockStep:
    block_number: int
    kind: str
    extrinsic_index: int | None
    event_index: int | None
    event_time: datetime | None
    observed_at: datetime | None
    available_at: datetime | None
    gap_start: int | None = None
    gap_end: int | None = None
    spec_version: int | None = None


@dataclass(frozen=True)
class ClockCheckpoint:
    block_number: int
    kind: str
    extrinsic_index: int | None
    event_index: int | None
    steps_emitted: int


@dataclass(frozen=True)
class ReplayResult:
    steps: tuple[ClockStep, ...]
    intents: tuple[OrderIntent, ...]
    checkpoint: ClockCheckpoint | None
    status: str
    seed: int
    strategy: str
    version: str
    config_hash: str
    warnings: tuple[str, ...]


def run_replay(
    sample: ClockSample,
    strategy: object,
    config: dict[str, object],
    config_hash: str,
    *,
    seed: int,
    resume: ClockCheckpoint | None = None,
    cancel: Callable[[], bool] | None = None,
) -> ReplayResult:
    """Walk one sample. The same inputs produce the same steps and intents."""
    name = strategy.name  # type: ignore[attr-defined]
    version = strategy.version  # type: ignore[attr-defined]
    checked = strategy.validate_config(config)  # type: ignore[attr-defined]
    if checked != config_hash:
        raise ConfigError("config hash does not match the strategy")
    adapter = BtssStrategyAdapter(strategy)
    steps: list[ClockStep] = []
    intents: list[OrderIntent] = []
    warnings = _orphans(sample)
    checkpoint: ClockCheckpoint | None = None
    emitted = 0 if resume is None else resume.steps_emitted
    for step in walk(sample):
        if resume is not None and _key(step) <= _checkpoint_key(resume):
            continue
        if cancel is not None and cancel():
            return ReplayResult(
                tuple(steps), tuple(intents), checkpoint, "cancelled", seed, name, version, config_hash, warnings
            )
        emitted += 1
        steps.append(step)
        checkpoint = ClockCheckpoint(step.block_number, step.kind, step.extrinsic_index, step.event_index, emitted)
        if step.kind in {"event", "bar"} and step.spec_version == 491 and _finalized(sample, step.block_number):
            context = _context(sample, step, config_hash)
            if context is not None:
                intents.extend(adapter.on_event(context))
    status = "partial" if _partial(sample) else "completed"
    return ReplayResult(tuple(steps), tuple(intents), checkpoint, status, seed, name, version, config_hash, warnings)


def walk(sample: ClockSample) -> Iterator[ClockStep]:
    """Yield steps in block, extrinsic, event, then bar order. One step is in memory at a time."""
    blocks = tuple(sorted(sample.blocks, key=lambda row: row.number))
    events: dict[int, list[TimedEvent]] = {}
    for row in sample.events:
        events.setdefault(row.block_number, []).append(row)
    for rows in events.values():
        rows.sort(key=lambda row: (row.extrinsic_index, row.event_index, row.event_time, row.name))
    bars: dict[int, list[TimedBar]] = {}
    for row in sample.bars:
        bars.setdefault(row.block_number, []).append(row)
    for rows in bars.values():
        rows.sort(key=lambda row: (row.lifecycle_id, row.source, row.event_time))
    previous: BlockSample | None = None
    for block in blocks:
        if previous is not None and block.number != previous.number + 1:
            yield ClockStep(
                previous.number + 1,
                "gap",
                None,
                None,
                None,
                None,
                None,
                previous.number + 1,
                block.number - 1,
                previous.spec_version,
            )
        if previous is None or previous.spec_version != block.spec_version:
            yield _mark(block, "spec", None, None)
        for lifecycle in _opening(sample.lifecycles, block.number):
            yield _mark(block, "lifecycle_open", None, lifecycle.lifecycle_id)
        for event in events.get(block.number, ()):
            if event.available_at > event.event_time:
                continue
            yield ClockStep(
                block.number,
                "event",
                event.extrinsic_index,
                event.event_index,
                event.event_time,
                event.observed_at,
                event.available_at,
                spec_version=block.spec_version,
            )
        for lifecycle in _closing(sample.lifecycles, block.number):
            yield _mark(block, "lifecycle_end", None, lifecycle.lifecycle_id)
        for bar in bars.get(block.number, ()):
            if bar.available_at > bar.event_time:
                continue
            yield ClockStep(
                block.number,
                "bar",
                None,
                None,
                bar.event_time,
                bar.observed_at,
                bar.available_at,
                spec_version=block.spec_version,
            )
        previous = block
    if sample.until_block is not None and blocks and blocks[-1].number < sample.until_block:
        last = blocks[-1]
        yield ClockStep(
            last.number + 1,
            "gap",
            None,
            None,
            None,
            None,
            None,
            last.number + 1,
            sample.until_block,
            last.spec_version,
        )


def _context(sample: ClockSample, step: ClockStep, config_hash: str) -> StrategyContext | None:
    lifecycle = _active(sample.lifecycles, step)
    if lifecycle is None or step.event_time is None:
        return None
    visible_bars = tuple(
        bar
        for bar in sample.bars
        if bar.lifecycle_id == lifecycle.lifecycle_id
        and bar.available_at <= step.event_time
        and (bar.block_number < step.block_number or (step.kind == "bar" and bar.block_number == step.block_number))
    )
    visible_features = tuple(
        row
        for row in sample.features
        if row.lifecycle_id == lifecycle.lifecycle_id
        and row.as_of_block <= step.block_number
        and row.available_at is not None
        and row.available_at <= step.event_time
    )
    identity = SubnetIdentity(
        lifecycle_id=lifecycle.lifecycle_id,
        netuid=lifecycle.netuid,
        mechanism=0 if lifecycle.market_kind == "root" else 1,
        market_kind=lifecycle.market_kind,
        registered_at_block=lifecycle.registered_at_block,
        ended_block=lifecycle.ended_block,
        network="finney",
        spec_version=step.spec_version or 0,
        block_number=step.block_number,
        block_hash=None,
        event_time=step.event_time,
        available_at=step.available_at,
        observed_at=step.observed_at,
        quality="incomplete",
    )
    market = MarketSnapshot(
        lifecycle_id=lifecycle.lifecycle_id,
        block_number=step.block_number,
        block_hash=None,
        event_time=step.event_time,
        available_at=step.available_at,
        observed_at=step.observed_at,
        source_id=f"{step.kind}:{step.block_number}",
        tao_reserve_rao=None,
        alpha_reserve_rao=None,
        spot_price_rao=None,
        fee_rate=None,
        quality="incomplete",
    )
    candles = tuple(
        CandleBar(bar.source, None, None, None, None, block_number=bar.block_number) for bar in visible_bars
    )
    return StrategyContext(
        identity=identity,
        market=market,
        features=visible_features,
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=True, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=step.block_number,
        as_of=step.event_time,
        config_hash=config_hash,
        input_version=f"{step.kind}:{step.extrinsic_index}:{step.event_index}",
        candles=candles,
    )


def _opening(lifecycles: tuple[LifecycleSample, ...], block_number: int) -> tuple[LifecycleSample, ...]:
    return tuple(sorted((row for row in lifecycles if row.registered_at_block == block_number), key=lambda row: row.lifecycle_id))


def _closing(lifecycles: tuple[LifecycleSample, ...], block_number: int) -> tuple[LifecycleSample, ...]:
    return tuple(sorted((row for row in lifecycles if row.ended_block == block_number), key=lambda row: row.lifecycle_id))


def _active(lifecycles: tuple[LifecycleSample, ...], step: ClockStep) -> LifecycleSample | None:
    rows = [
        row
        for row in lifecycles
        if row.registered_at_block <= step.block_number
        and (row.ended_block is None or row.ended_block >= step.block_number)
        and row.market_kind == "alpha_amm"
    ]
    if not rows:
        return None
    return sorted(rows, key=lambda row: row.lifecycle_id)[0]


def _mark(block: BlockSample, kind: str, extrinsic: int | None, event_index: int | None) -> ClockStep:
    return ClockStep(
        block.number,
        kind,
        extrinsic,
        event_index,
        block.block_time,
        None,
        block.block_time,
        spec_version=block.spec_version,
    )


def _orphans(sample: ClockSample) -> tuple[str, ...]:
    numbers = {row.number for row in sample.blocks}
    warnings: list[str] = []
    if any(row.block_number not in numbers for row in sample.events):
        warnings.append("orphan_event")
    if any(row.block_number not in numbers for row in sample.bars):
        warnings.append("orphan_bar")
    if any(row.available_at > row.event_time for row in sample.events):
        warnings.append("late_event")
    if any(row.available_at > row.event_time for row in sample.bars):
        warnings.append("late_bar")
    if any(not row.finalized for row in sample.blocks):
        warnings.append("non_finalized")
    return tuple(warnings)


def _finalized(sample: ClockSample, block_number: int) -> bool:
    return any(row.number == block_number and row.finalized for row in sample.blocks)


def _partial(sample: ClockSample) -> bool:
    if sample.until_block is None or not sample.blocks:
        return False
    return max(row.number for row in sample.blocks) < sample.until_block


def _key(step: ClockStep) -> tuple[int, int, int, int]:
    order = {"gap": 0, "spec": 1, "lifecycle_open": 2, "event": 3, "lifecycle_end": 4, "bar": 5}
    return (
        step.block_number,
        order[step.kind],
        -1 if step.extrinsic_index is None else step.extrinsic_index,
        -1 if step.event_index is None else step.event_index,
    )


def _checkpoint_key(checkpoint: ClockCheckpoint) -> tuple[int, int, int, int]:
    order = {"gap": 0, "spec": 1, "lifecycle_open": 2, "event": 3, "lifecycle_end": 4, "bar": 5}
    return (
        checkpoint.block_number,
        order[checkpoint.kind],
        -1 if checkpoint.extrinsic_index is None else checkpoint.extrinsic_index,
        -1 if checkpoint.event_index is None else checkpoint.event_index,
    )
