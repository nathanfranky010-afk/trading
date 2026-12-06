"""Read-only ranking slots from sealed publications and later warehouse prices.

No writes. A missing later price stays missing. The chain fee is not read;
the round-trip cost uses the code default 33/65535 from app.blockchain.parse,
labeled as such, and only when both spots were stored.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.application.score_publication import payload_checksum
from app.backtesting.ranking_edge import RankingConfig, Slot, regime_label
from app.blockchain.parse import FEE_RATE_DENOMINATOR

CODE_FEE_RATE = 33
REFERENCE_RAO = 1_000_000_000


@dataclass(frozen=True)
class SealedPublication:
    block: int
    revision: int
    payload: str
    checksum: str | None = None


@dataclass(frozen=True)
class StoredMark:
    lifecycle_id: int
    block: int
    spot_rao: int | None
    reserve_rao: int | None = None


@dataclass(frozen=True)
class StoredUsd:
    block: int
    price: str


def load_slots_from_connection(connection, config: RankingConfig | None = None) -> tuple[Slot, ...]:
    """Read sealed publications and the pool rows at those blocks. The caller sets read-only."""
    from sqlalchemy import bindparam, text

    settings = config or RankingConfig()
    published = connection.execute(
        text(
            "SELECT block_number, revision, payload, checksum FROM btis.score_publications "
            "ORDER BY block_number, revision"
        )
    ).all()
    publications = tuple(
        SealedPublication(int(row.block_number), int(row.revision), str(row.payload), str(row.checksum))
        for row in published
    )
    if not publications:
        return ()
    blocks = []
    for item in publications:
        for delta in (0, settings.horizon_blocks, settings.horizon_blocks + 1, settings.horizon_blocks + 5, -settings.horizon_blocks):
            block = item.block + delta
            if block >= 0:
                blocks.append(block)
    statement = text(
        "SELECT lifecycle_id, block_number, spot_price_rao, tao_reserve_rao "
        "FROM btis.subnet_pool_snapshots WHERE block_number IN :blocks"
    ).bindparams(bindparam("blocks", expanding=True))
    marks = tuple(
        StoredMark(
            int(row.lifecycle_id),
            int(row.block_number),
            None if row.spot_price_rao is None else int(row.spot_price_rao),
            None if row.tao_reserve_rao is None else int(row.tao_reserve_rao),
        )
        for row in connection.execute(statement, {"blocks": sorted(set(blocks))})
    )
    return slots_from_warehouse(publications, marks, (), settings)


def slots_from_warehouse(
    publications: tuple[SealedPublication, ...],
    marks: tuple[StoredMark, ...],
    usd: tuple[StoredUsd, ...] = (),
    config: RankingConfig | None = None,
) -> tuple[Slot, ...]:
    """One slot per sealed block, kept only when the previous slot is a full horizon earlier."""
    settings = config or RankingConfig()
    sealed = _valid_publications(publications)
    chosen = _spaced(sealed, settings.horizon_blocks)
    if not chosen:
        return ()
    names = _intersection(chosen)
    slots = []
    for index, item in enumerate(chosen):
        entry = _marks_at(marks, item.block)
        later_block = item.block + settings.horizon_blocks
        later = _marks_at(marks, later_block, at_or_after=True)
        delay_maps = {}
        for delay in (0, 1, 5):
            delay_maps[delay] = _nets(names, entry, _marks_at(marks, item.block + delay + settings.horizon_blocks, at_or_after=True), settings)
        after = _nets(names, entry, later, settings)
        before = _nets(names, entry, later, settings, fee=False)
        filled = all(after[name] is not None for name in names) and bool(names)
        slots.append(
            Slot(
                slot_id=index,
                block=item.block,
                eligible=names,
                scores={name: item.scores[name] for name in names},
                reserves={name: int(entry.get(name, (None, 0))[1] or 0) for name in names},
                momentum={name: _momentum(marks, name, item.block, settings.horizon_blocks) for name in names},
                net_after_cost={name: int(after[name] or 0) for name in names},
                net_before_cost={name: int(before[name] or 0) for name in names},
                regime=_regime(usd, item.block, settings),
                delay_nets={delay: {name: int(values[name] or 0) for name in names} for delay, values in delay_maps.items()},
                halved_pool_net={name: int(after[name] or 0) for name in names},
                status="filled" if filled else "no_quote",
                score_as_of={name: item.block for name in names},
            )
        )
    return tuple(slots)


def _valid_publications(publications: tuple[SealedPublication, ...]) -> tuple[_Parsed, ...]:
    latest: dict[int, SealedPublication] = {}
    for item in publications:
        current = latest.get(item.block)
        if current is None or item.revision >= current.revision:
            latest[item.block] = item
    parsed = []
    for block in sorted(latest):
        item = latest[block]
        if item.checksum is not None and payload_checksum(item.payload) != item.checksum:
            continue
        body = json.loads(item.payload)
        scores = {}
        for row in body.get("rows") or []:
            if row.get("score") is None:
                continue
            scores[int(row["lifecycle_id"])] = str(row["score"])
        parsed.append(_Parsed(block, scores))
    return tuple(parsed)


@dataclass(frozen=True)
class _Parsed:
    block: int
    scores: dict[int, str]


def _spaced(items: tuple[_Parsed, ...], horizon: int) -> tuple[_Parsed, ...]:
    chosen: list[_Parsed] = []
    for item in items:
        if not item.scores:
            continue
        if chosen and item.block < chosen[-1].block + horizon:
            continue
        chosen.append(item)
    return tuple(chosen)


def _intersection(items: tuple[_Parsed, ...]) -> tuple[int, ...]:
    names = set(items[0].scores)
    for item in items[1:]:
        names &= set(item.scores)
    return tuple(sorted(names))


def _marks_at(marks: tuple[StoredMark, ...], block: int, *, at_or_after: bool = False) -> dict[int, tuple[int | None, int | None]]:
    found: dict[int, tuple[int | None, int | None]] = {}
    best: dict[int, int] = {}
    for mark in marks:
        if at_or_after:
            if mark.block < block:
                continue
        elif mark.block != block:
            continue
        previous = best.get(mark.lifecycle_id)
        if previous is None or mark.block < previous:
            best[mark.lifecycle_id] = mark.block
            found[mark.lifecycle_id] = (mark.spot_rao, mark.reserve_rao)
    return found


def _nets(
    names: tuple[int, ...],
    entry: dict[int, tuple[int | None, int | None]],
    later: dict[int, tuple[int | None, int | None]],
    config: RankingConfig,
    *,
    fee: bool = True,
) -> dict[int, int | None]:
    size = REFERENCE_RAO
    cost = _round_trip_fee(size) if fee else 0
    result: dict[int, int | None] = {}
    for name in names:
        start = entry.get(name, (None, None))[0]
        end = later.get(name, (None, None))[0]
        if start is None or end is None or start <= 0:
            result[name] = None
            continue
        gross = size * (end - start) // start
        result[name] = gross - cost
    return result


def _round_trip_fee(size_rao: int) -> int:
    """Two swaps at the code default 33/65535. Not a chain storage read."""
    one = (size_rao * CODE_FEE_RATE) // FEE_RATE_DENOMINATOR
    return one * 2


def _momentum(marks: tuple[StoredMark, ...], lifecycle_id: int, block: int, horizon: int) -> str:
    earlier = None
    current = None
    for mark in marks:
        if mark.lifecycle_id != lifecycle_id or mark.spot_rao is None:
            continue
        if mark.block == block:
            current = mark.spot_rao
        if mark.block == block - horizon:
            earlier = mark.spot_rao
    if earlier is None or current is None or earlier <= 0:
        return "0"
    return str((current - earlier) * 100 // earlier)


def _regime(usd: tuple[StoredUsd, ...], block: int, config: RankingConfig) -> str | None:
    earlier = [row for row in usd if row.block <= block - config.horizon_blocks]
    current = [row for row in usd if row.block <= block]
    if not earlier or not current:
        return None
    start = float(earlier[-1].price)
    end = float(current[-1].price)
    if start <= 0:
        return None
    return regime_label((end - start) / start, config)
