"""Preflight for a historical sample. A missing amount stays missing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

Mode = Literal["strict", "permissive"]
STAKE_EVENTS = frozenset({"StakeAdded", "StakeRemoved"})


class PreflightFailure(Exception):
    """The sample failed a deterministic check. `codes` is the stable list."""

    def __init__(self, codes: tuple[str, ...]) -> None:
        self.codes = codes
        super().__init__(", ".join(codes))


@dataclass(frozen=True)
class BlockSample:
    number: int
    block_hash: str
    parent_hash: str | None
    block_time: datetime | None
    spec_version: int | None
    finalized: bool


@dataclass(frozen=True)
class EventSample:
    block_number: int
    event_index: int
    name: str


@dataclass(frozen=True)
class LifecycleSample:
    lifecycle_id: int
    netuid: int
    registered_at_block: int
    ended_block: int | None
    market_kind: str


@dataclass(frozen=True)
class PoolSample:
    block_number: int
    lifecycle_id: int
    tao_reserve_rao: int | None
    alpha_reserve_rao: int | None
    spot_price_rao: int | None
    fee_rate: int | None


@dataclass(frozen=True)
class TradeSample:
    block_number: int
    event_index: int
    lifecycle_id: int
    direction: str | None
    fee_rao: int | None
    fee_known: bool


@dataclass(frozen=True)
class CandleSample:
    lifecycle_id: int
    block_number: int | None
    source: str


@dataclass(frozen=True)
class WalletSample:
    block_number: int
    amount_rao: int | None


@dataclass(frozen=True)
class FxSample:
    provider: str
    observed_at: datetime
    price_usd: int | None


@dataclass(frozen=True)
class HistorySample:
    blocks: tuple[BlockSample, ...] = ()
    events: tuple[EventSample, ...] = ()
    lifecycles: tuple[LifecycleSample, ...] = ()
    pools: tuple[PoolSample, ...] = ()
    trades: tuple[TradeSample, ...] = ()
    candles: tuple[CandleSample, ...] = ()
    wallets: tuple[WalletSample, ...] = ()
    fx: tuple[FxSample, ...] = ()
    fx_required: bool = False


@dataclass(frozen=True)
class CoverageCell:
    lifecycle_id: int | None
    netuid: int | None
    field: str
    source: str
    start_block: int | None
    end_block: int | None
    grade: str


@dataclass(frozen=True)
class PreflightReport:
    mode: str
    codes: tuple[str, ...]
    cells: tuple[CoverageCell, ...]


def preflight(sample: HistorySample, mode: Mode = "strict", specs: frozenset[int] = frozenset({491})) -> PreflightReport:
    """Accept a complete sample. Strict mode rejects a missing mandatory field. A spec outside `specs` is rejected."""
    hard, soft = _inspect(sample, specs)
    if hard or (mode == "strict" and soft):
        raise PreflightFailure(hard + soft)
    return PreflightReport(mode, soft, _cells(sample, soft))


def _inspect(sample: HistorySample, specs: frozenset[int]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    hard: list[str] = []
    soft: list[str] = []
    _blocks(sample.blocks, hard, specs)
    _events(sample.events, sample.trades, hard, soft)
    _pools(sample, hard, soft)
    _trades(sample, hard, soft)
    _candles(sample.candles, hard)
    _wallets(sample.wallets, hard, soft)
    _fx(sample, hard, soft)
    return _unique(hard), _unique(soft)


def _blocks(blocks: tuple[BlockSample, ...], hard: list[str], specs: frozenset[int]) -> None:
    if not blocks:
        hard.append("missing_block")
        return
    ordered = tuple(sorted(blocks, key=lambda row: row.number))
    seen: set[int] = set()
    hashes: set[str] = set()
    unique: list[BlockSample] = []
    for row in ordered:
        if row.number in seen:
            hard.append("duplicate_block")
        else:
            seen.add(row.number)
            unique.append(row)
        if not row.block_hash:
            hard.append("missing_hash")
        elif row.block_hash in hashes:
            hard.append("duplicate_hash")
        else:
            hashes.add(row.block_hash)
        if not row.finalized:
            hard.append("non_finalized")
        if row.spec_version is None:
            hard.append("missing_spec")
        elif row.spec_version not in specs:
            hard.append("unsupported_spec")
        if row.block_time is None:
            hard.append("missing_time")
    for earlier, later in zip(unique, unique[1:]):
        if later.number != earlier.number + 1:
            hard.append("missing_block")
        if later.parent_hash is None:
            hard.append("missing_parent")
        elif later.parent_hash != earlier.block_hash:
            hard.append("parent_mismatch")
        if earlier.block_time is not None and later.block_time is not None:
            if later.block_time < earlier.block_time:
                hard.append("reversed_time")
            elif later.block_time == earlier.block_time:
                hard.append("conflicting_time")


def _events(
    events: tuple[EventSample, ...],
    trades: tuple[TradeSample, ...],
    hard: list[str],
    soft: list[str],
) -> None:
    by_block: dict[int, list[int]] = {}
    trade_keys = {(row.block_number, row.event_index) for row in trades}
    for row in events:
        indexes = by_block.setdefault(row.block_number, [])
        if indexes and row.event_index < indexes[-1]:
            hard.append("reversed_event")
        if row.event_index in indexes:
            hard.append("duplicate_event")
        indexes.append(row.event_index)
        if row.name in STAKE_EVENTS and (row.block_number, row.event_index) not in trade_keys:
            soft.append("unclassified_stake")


def _pools(sample: HistorySample, hard: list[str], soft: list[str]) -> None:
    if not sample.pools:
        soft.append("missing_pool")
        return
    lifecycles = {row.lifecycle_id: row for row in sample.lifecycles}
    seen: dict[tuple[int, int], tuple[int | None, int | None]] = {}
    for row in sample.pools:
        if _negative(row.tao_reserve_rao) or _negative(row.alpha_reserve_rao) or _negative(row.spot_price_rao) or _negative(row.fee_rate):
            hard.append("negative_amount")
        key = (row.lifecycle_id, row.block_number)
        reserves = (row.tao_reserve_rao, row.alpha_reserve_rao)
        if key in seen and seen[key] != reserves:
            hard.append("conflicting_reserve")
        elif key in seen:
            hard.append("duplicate_pool")
        seen[key] = reserves
        lifecycle = lifecycles.get(row.lifecycle_id)
        if lifecycle is None or row.block_number < lifecycle.registered_at_block or (
            lifecycle.ended_block is not None and row.block_number > lifecycle.ended_block
        ):
            hard.append("lifecycle_outside")
        if row.tao_reserve_rao is None or row.alpha_reserve_rao is None:
            soft.append("missing_reserve")
        if row.spot_price_rao is None:
            soft.append("missing_spot")
        if row.fee_rate is None:
            soft.append("missing_fee")


def _trades(sample: HistorySample, hard: list[str], soft: list[str]) -> None:
    lifecycles = {row.lifecycle_id: row for row in sample.lifecycles}
    for row in sample.trades:
        if _negative(row.fee_rao):
            hard.append("negative_amount")
        lifecycle = lifecycles.get(row.lifecycle_id)
        if lifecycle is not None and lifecycle.market_kind == "root":
            hard.append("root_trade")
        if row.direction is None:
            soft.append("missing_direction")
        if not row.fee_known or row.fee_rao is None:
            soft.append("uncertain_fee")


def _candles(candles: tuple[CandleSample, ...], hard: list[str]) -> None:
    sources: dict[tuple[int, int], set[str]] = {}
    for row in candles:
        if row.block_number is None:
            hard.append("unstamped_candle")
            continue
        bucket = sources.setdefault((row.lifecycle_id, row.block_number), set())
        bucket.add(row.source)
        if len(bucket) > 1:
            hard.append("mixed_candle")


def _wallets(wallets: tuple[WalletSample, ...], hard: list[str], soft: list[str]) -> None:
    for row in wallets:
        if _negative(row.amount_rao):
            hard.append("negative_amount")
        if row.amount_rao is None:
            soft.append("incomplete_wallet")


def _fx(sample: HistorySample, hard: list[str], soft: list[str]) -> None:
    if sample.fx_required and not sample.fx:
        soft.append("missing_fx")
    seen: dict[datetime, int | None] = {}
    for row in sample.fx:
        if row.price_usd is None:
            soft.append("missing_fx")
            continue
        if _negative(row.price_usd):
            hard.append("negative_amount")
        previous = seen.get(row.observed_at)
        if previous is not None and previous != row.price_usd:
            hard.append("provider_conflict")
        seen.setdefault(row.observed_at, row.price_usd)


def _cells(sample: HistorySample, soft: tuple[str, ...]) -> tuple[CoverageCell, ...]:
    start, end = _span(sample.blocks)
    lifecycle_id, netuid = _identity(sample)
    flags = set(soft)
    return (
        _cell(lifecycle_id, netuid, "block_hash", "blocks", start, end, "absent" if not sample.blocks else "observed"),
        _cell(lifecycle_id, netuid, "spot_price_rao", "subnet_pool_snapshots", start, end, _grade(not sample.pools, "missing_spot" in flags)),
        _cell(lifecycle_id, netuid, "fee_rate", "subnet_pool_snapshots", start, end, _grade(not sample.pools, "missing_fee" in flags)),
        _cell(lifecycle_id, netuid, "tao_reserve_rao", "subnet_pool_snapshots", start, end, _grade(not sample.pools, "missing_reserve" in flags)),
        _cell(lifecycle_id, netuid, "direction", "market_transactions", start, end, _grade(not sample.trades, "missing_direction" in flags or "unclassified_stake" in flags)),
        _cell(lifecycle_id, netuid, "fee_rao", "market_transactions", start, end, _grade(not sample.trades, "uncertain_fee" in flags)),
        _cell(lifecycle_id, netuid, "block_number", "market_candles", start, end, "absent" if not sample.candles else "observed"),
    )


def _grade(empty: bool, withheld: bool) -> str:
    if empty:
        return "absent"
    if withheld:
        return "withheld"
    return "observed"


def _cell(
    lifecycle_id: int | None,
    netuid: int | None,
    field: str,
    source: str,
    start_block: int | None,
    end_block: int | None,
    grade: str,
) -> CoverageCell:
    return CoverageCell(lifecycle_id, netuid, field, source, start_block, end_block, grade)


def _span(blocks: tuple[BlockSample, ...]) -> tuple[int | None, int | None]:
    if not blocks:
        return None, None
    numbers = [row.number for row in blocks]
    return min(numbers), max(numbers)


def _identity(sample: HistorySample) -> tuple[int | None, int | None]:
    if len(sample.lifecycles) != 1:
        return None, None
    row = sample.lifecycles[0]
    return row.lifecycle_id, row.netuid


def _negative(value: int | None) -> bool:
    return value is not None and value < 0


def _unique(codes: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(codes))
