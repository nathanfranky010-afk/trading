"""Per-lifecycle pool snapshot probes.

`DISTINCT ON (lifecycle_id)` sorts every row in the block-number partitions.
PostgreSQL 14 will not skip-scan an index on `(lifecycle_id, block_number)`
for that plan. One `LIMIT 1` probe per lifecycle uses
`ix_subnet_pool_snapshots_lifecycle_block`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from decimal import Decimal

from sqlalchemy import BigInteger, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause

from app.database.models import SubnetPoolSnapshot

SNAPSHOTS = "btis.subnet_pool_snapshots"
BLOCKS = "btis.blocks"
_RELATION = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)?$")

OpeningRow = tuple[int, Decimal | None]
OpeningQuery = Callable[..., dict[int, OpeningRow]]


def latest_snapshots(
    session: Session,
    lifecycle_ids: Sequence[int],
    as_of_block: int,
    *,
    table: str = SNAPSHOTS,
) -> list[SubnetPoolSnapshot]:
    """Latest stored pool at or before `as_of_block`, one row per lifecycle."""
    return [_snapshot(row) for row in latest_snapshot_rows(session, lifecycle_ids, as_of_block, table=table)]


def latest_snapshot_rows(session: Session, lifecycle_ids: Sequence[int], as_of_block: int, *, table: str = SNAPSHOTS):
    ids = _ids(lifecycle_ids)
    if not ids:
        return []
    statement = _latest_statement(table)
    return list(session.execute(statement, {"lifecycle_ids": ids, "as_of_block": as_of_block}))


def latest_pool_rows(
    session: Session,
    lifecycle_ids: Sequence[int],
    as_of_block: int,
    *,
    table: str = SNAPSHOTS,
    blocks: str = BLOCKS,
):
    """Latest pool joined to its block, for the analytics publish path."""
    ids = _ids(lifecycle_ids)
    if not ids:
        return []
    statement = _points_statement(table, blocks)
    return list(session.execute(statement, {"lifecycle_ids": ids, "as_of_block": as_of_block}))


def opening_reserve_rows(
    session: Session,
    lifecycle_ids: Sequence[int],
    as_of_block: int,
    *,
    table: str = SNAPSHOTS,
) -> dict[int, OpeningRow]:
    """Earliest row at or before `as_of_block` whose TAO reserve was observed.

    A NULL reserve stays missing. Zero is an observed reserve.
    """
    ids = _ids(lifecycle_ids)
    if not ids:
        return {}
    statement = _opening_statement(table)
    found: dict[int, OpeningRow] = {}
    for row in session.execute(statement, {"lifecycle_ids": ids, "as_of_block": as_of_block}):
        found[int(row.lifecycle_id)] = (int(row.block_number), _amount(row.tao_reserve_rao))
    return found


class OpeningReserveCache:
    """Reuse the earliest observed reserve across the blocks of one pass.

    Once a lifecycle has an observed reserve, a later block keeps that row.
    A block before the row still has no opening reserve. Lifecycles that
    have none are read again only when the decision block moves forward.
    """

    def __init__(self, *, table: str = SNAPSHOTS, query: OpeningQuery | None = None) -> None:
        self._table = table
        self._query = opening_reserve_rows if query is None else query
        self._found: dict[int, OpeningRow] = {}
        self._absent_through: dict[int, int] = {}

    def get(self, session: Session, lifecycle_ids: Sequence[int], as_of_block: int) -> dict[int, OpeningRow]:
        needed: list[int] = []
        found: dict[int, OpeningRow] = {}
        for lifecycle_id in _ids(lifecycle_ids):
            cached = self._found.get(lifecycle_id)
            if cached is not None:
                if cached[0] <= as_of_block:
                    found[lifecycle_id] = cached
                continue
            absent = self._absent_through.get(lifecycle_id)
            if absent is not None and absent >= as_of_block:
                continue
            needed.append(lifecycle_id)
        if not needed:
            return found
        rows = self._query(session, needed, as_of_block, table=self._table)
        for lifecycle_id in needed:
            row = rows.get(lifecycle_id)
            if row is None:
                previous = self._absent_through.get(lifecycle_id, -1)
                if as_of_block > previous:
                    self._absent_through[lifecycle_id] = as_of_block
                continue
            self._found[lifecycle_id] = row
            self._absent_through.pop(lifecycle_id, None)
            if row[0] <= as_of_block:
                found[lifecycle_id] = row
        return found


def _latest_statement(table: str) -> TextClause:
    relation = _relation(table)
    return _statement(
        f"""
        SELECT s.*
        FROM unnest(CAST(:lifecycle_ids AS bigint[])) AS ids(lifecycle_id)
        CROSS JOIN LATERAL (
            SELECT *
            FROM {relation} AS snap
            WHERE snap.lifecycle_id = ids.lifecycle_id
              AND snap.block_number <= :as_of_block
            ORDER BY snap.block_number DESC
            LIMIT 1
        ) AS s
        ORDER BY s.lifecycle_id
        """
    )


def _opening_statement(table: str) -> TextClause:
    relation = _relation(table)
    return _statement(
        f"""
        SELECT s.lifecycle_id, s.block_number, s.tao_reserve_rao
        FROM unnest(CAST(:lifecycle_ids AS bigint[])) AS ids(lifecycle_id)
        CROSS JOIN LATERAL (
            SELECT snap.lifecycle_id, snap.block_number, snap.tao_reserve_rao
            FROM {relation} AS snap
            WHERE snap.lifecycle_id = ids.lifecycle_id
              AND snap.block_number <= :as_of_block
              AND snap.tao_reserve_rao IS NOT NULL
            ORDER BY snap.block_number ASC
            LIMIT 1
        ) AS s
        ORDER BY s.lifecycle_id
        """
    )


def _points_statement(table: str, blocks: str) -> TextClause:
    relation = _relation(table)
    block_relation = _relation(blocks)
    return _statement(
        f"""
        SELECT s.block_number, s.lifecycle_id, s.tao_reserve_rao,
               s.alpha_reserve_rao, s.spot_price_rao, blk.block_time
        FROM unnest(CAST(:lifecycle_ids AS bigint[])) AS ids(lifecycle_id)
        CROSS JOIN LATERAL (
            SELECT snap.block_number, snap.lifecycle_id, snap.tao_reserve_rao,
                   snap.alpha_reserve_rao, snap.spot_price_rao
            FROM {relation} AS snap
            WHERE snap.lifecycle_id = ids.lifecycle_id
              AND snap.block_number <= :as_of_block
            ORDER BY snap.block_number DESC
            LIMIT 1
        ) AS s
        JOIN {block_relation} AS blk ON blk.block_number = s.block_number
        ORDER BY s.lifecycle_id
        """
    )


def _statement(sql: str) -> TextClause:
    return text(sql).bindparams(
        bindparam("lifecycle_ids", type_=ARRAY(BigInteger())),
        bindparam("as_of_block", type_=BigInteger()),
    )


def _snapshot(row) -> SubnetPoolSnapshot:
    data = row._mapping
    values = {column.key: data[column.key] for column in SubnetPoolSnapshot.__table__.columns}
    values["block_number"] = int(values["block_number"])
    values["lifecycle_id"] = int(values["lifecycle_id"])
    return SubnetPoolSnapshot(**values)


def _ids(lifecycle_ids: Sequence[int]) -> list[int]:
    seen: set[int] = set()
    ordered: list[int] = []
    for raw in lifecycle_ids:
        lifecycle_id = int(raw)
        if lifecycle_id in seen:
            continue
        seen.add(lifecycle_id)
        ordered.append(lifecycle_id)
    return ordered


def _amount(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)


def _relation(name: str) -> str:
    if not _RELATION.fullmatch(name):
        raise ValueError(f"unexpected relation {name!r}")
    return name
