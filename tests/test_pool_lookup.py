"""Pool snapshot probes match the old DISTINCT ON rows.

The fixture is a temporary table, so the comparison does not sort
btis.subnet_pool_snapshots. NULL reserves stay missing. Zero is kept. A fractional rao amount cannot be
stored in numeric(78, 0); `_rao` still turns that value into a missing reserve.
Equal reserves on two blocks follow block order. A row past as_of_block
stays out. The primary key makes block_number unique per lifecycle, so
DISTINCT ON has no second sort key to break a tie.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import BigInteger, bindparam, create_engine, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.publish import _latest_pools
from app.database.pool_index import (
    assert_not_production_database,
    drop_pool_lifecycle_index,
    ensure_pool_lifecycle_index,
)
from app.database.pool_lookup import (
    OpeningReserveCache,
    _latest_statement,
    _opening_statement,
    latest_snapshots,
    opening_reserve_rows,
)
from app.strategy.publish import _rao

WHEN = datetime(2026, 12, 6, tzinfo=timezone.utc)
FIXTURE = "pool_lookup_equivalence"
_SMALL_RELATION = 100 * 1024 * 1024
A, B, C, D, E, G, ORPHAN, MISSING = 910_001, 910_002, 910_003, 910_004, 910_005, 910_006, 910_007, 910_008


def test_production_database_name_is_refused() -> None:
    with pytest.raises(RuntimeError, match="btis"):
        assert_not_production_database("btis")
    with pytest.raises(RuntimeError, match="btis"):
        assert_not_production_database("BTIS")
    assert_not_production_database("btis_test")
    assert_not_production_database(None)


def test_opening_cache_reuses_a_reserve_found_on_an_earlier_block() -> None:
    calls: list[tuple[tuple[int, ...], int]] = []

    def query(_session, lifecycle_ids, as_of_block, *, table):
        assert table == "btis.subnet_pool_snapshots"
        calls.append((tuple(lifecycle_ids), as_of_block))
        found = {}
        if 1 in lifecycle_ids and as_of_block >= 12:
            found[1] = (12, Decimal(5))
        return found

    cache = OpeningReserveCache(query=query)
    assert cache.get(None, [1, 2], 10) == {}
    assert cache.get(None, [1, 2], 12) == {1: (12, Decimal(5))}
    assert cache.get(None, [1, 2], 18) == {1: (12, Decimal(5))}
    assert calls == [((1, 2), 10), ((1, 2), 12), ((2,), 18)]

    later = OpeningReserveCache(query=query)
    assert later.get(None, [1], 18) == {1: (12, Decimal(5))}
    assert later.get(None, [1], 10) == {}
    assert _rao(Decimal("1.5")) is None
    assert _rao(Decimal(0)) == 0


def test_probes_match_distinct_on_including_null_zero_and_equal_reserves() -> None:
    engine, connection, transaction, session = _session()
    try:
        origin = _origin(session)
        _fixture(session, origin)
        asked = [A, B, C, D, G, ORPHAN, MISSING, A]
        cutoffs = [origin - 1, origin, origin + 2, origin + 5, origin + 8, origin + 100]
        cache = OpeningReserveCache(table=FIXTURE)
        for as_of in cutoffs:
            assert _snapshot_rows(session, asked, as_of) == _legacy_snapshots(session, asked, as_of)
            assert opening_reserve_rows(session, asked, as_of, table=FIXTURE) == _legacy_opening(session, asked, as_of)
            assert cache.get(session, asked, as_of) == _legacy_opening(session, asked, as_of)
            assert _same_points(_points(session, asked, as_of), _legacy_points(session, asked, as_of))
        high_then_low = OpeningReserveCache(table=FIXTURE)
        assert high_then_low.get(session, asked, origin + 8) == _legacy_opening(session, asked, origin + 8)
        assert high_then_low.get(session, asked, origin) == _legacy_opening(session, asked, origin)
        _expect_edges(session, asked, origin)
        transaction.rollback()
    finally:
        connection.close()
        engine.dispose()


def test_lifecycle_index_is_used_and_inherited() -> None:
    engine = _engine()
    try:
        size = _relation_size(engine)
        with _autocommit(engine) as connection:
            if not _parent_valid(connection) and size > _SMALL_RELATION:
                pytest.skip("refusing to build the lifecycle index on a large subnet_pool_snapshots from the test suite")
            if size <= _SMALL_RELATION:
                ensure_pool_lifecycle_index(connection)
                ensure_pool_lifecycle_index(connection)
        if not _parent_valid_engine(engine):
            pytest.skip("lifecycle index is not present")
        plan = _plan(engine, _latest_statement("btis.subnet_pool_snapshots"))
        opening = _plan(engine, _opening_statement("btis.subnet_pool_snapshots"))
        assert "ix_pool_lifecycle" in plan
        assert "Index Cond" in plan
        assert "Sort Key: snap.block_number" not in plan
        assert "ix_pool_lifecycle" in opening
        assert "Index Scan Backward" in opening or "Index Scan" in opening
        if size <= _SMALL_RELATION:
            _assert_new_partition_inherits(engine)
            with _autocommit(engine) as connection:
                drop_pool_lifecycle_index(connection)
                assert _parent_valid(connection) is False
                ensure_pool_lifecycle_index(connection)
                assert _parent_valid(connection) is True
    finally:
        engine.dispose()


def _expect_edges(session: Session, asked: list[int], origin: int) -> None:
    at_first = _snapshot_rows(session, asked, origin)
    at_mid = _snapshot_rows(session, asked, origin + 5)
    at_last = _snapshot_rows(session, asked, origin + 8)
    assert at_first[A]["tao_reserve_rao"] is None
    assert at_first[B]["tao_reserve_rao"] == Decimal(0)
    assert at_first[B]["block_number"] == origin
    assert E not in at_last
    assert MISSING not in at_last
    assert at_mid[A]["block_number"] == origin + 5
    assert at_mid[A]["tao_reserve_rao"] == Decimal(5)
    assert at_mid[A]["fee_rate"] == 3
    assert at_last[A]["block_number"] == origin + 8
    assert at_last[A]["tao_reserve_rao"] is None
    assert at_last[A]["spot_price_rao"] == Decimal(9)
    opening = opening_reserve_rows(session, asked, origin + 8, table=FIXTURE)
    assert A not in opening_reserve_rows(session, asked, origin, table=FIXTURE)
    assert opening[A] == (origin + 2, Decimal(5))
    assert opening[B] == (origin, Decimal(0))
    assert opening[G] == (origin, Decimal(15))
    assert C not in opening
    assert ORPHAN in _snapshot_rows(session, asked, origin + 100)
    points = _points(session, asked, origin + 100)
    assert ORPHAN not in points
    assert points[G].spot_price_rao == 25
    assert _points(session, asked, origin)[B].tao_reserve_rao == 0
    assert points[B].tao_reserve_rao == 4
    assert points[A].tao_reserve_rao is None
    mapped = {
        lifecycle_id: _rao(value)
        for lifecycle_id, (_block, value) in OpeningReserveCache(table=FIXTURE).get(session, asked, origin + 8).items()
    }
    assert mapped[A] == 5
    assert mapped[B] == 0
    assert mapped[G] == 15
    assert mapped[D] == 7


def _snapshot_rows(session: Session, lifecycle_ids: list[int], as_of: int) -> dict[int, dict]:
    rows = latest_snapshots(session, lifecycle_ids, as_of, table=FIXTURE)
    return {
        row.lifecycle_id: {
            "block_number": row.block_number,
            "tao_reserve_rao": row.tao_reserve_rao,
            "alpha_reserve_rao": row.alpha_reserve_rao,
            "spot_price_rao": row.spot_price_rao,
            "fee_rate": row.fee_rate,
        }
        for row in rows
    }


def _legacy_snapshots(session: Session, lifecycle_ids: list[int], as_of: int) -> dict[int, dict]:
    rows = session.execute(
        _bound(
            f"""
            SELECT DISTINCT ON (lifecycle_id)
                   block_number, lifecycle_id, tao_reserve_rao, alpha_reserve_rao, spot_price_rao, fee_rate
            FROM {FIXTURE}
            WHERE lifecycle_id = ANY(CAST(:lifecycle_ids AS bigint[]))
              AND block_number <= :as_of_block
            ORDER BY lifecycle_id, block_number DESC
            """
        ),
        {"lifecycle_ids": lifecycle_ids, "as_of_block": as_of},
    )
    return {
        int(row.lifecycle_id): {
            "block_number": int(row.block_number),
            "tao_reserve_rao": row.tao_reserve_rao,
            "alpha_reserve_rao": row.alpha_reserve_rao,
            "spot_price_rao": row.spot_price_rao,
            "fee_rate": row.fee_rate,
        }
        for row in rows
    }


def _legacy_opening(session: Session, lifecycle_ids: list[int], as_of: int) -> dict[int, tuple[int, Decimal | None]]:
    rows = session.execute(
        _bound(
            f"""
            SELECT DISTINCT ON (lifecycle_id) lifecycle_id, block_number, tao_reserve_rao
            FROM {FIXTURE}
            WHERE lifecycle_id = ANY(CAST(:lifecycle_ids AS bigint[]))
              AND block_number <= :as_of_block
              AND tao_reserve_rao IS NOT NULL
            ORDER BY lifecycle_id, block_number ASC
            """
        ),
        {"lifecycle_ids": lifecycle_ids, "as_of_block": as_of},
    )
    return {int(row.lifecycle_id): (int(row.block_number), row.tao_reserve_rao) for row in rows}


def _points(session: Session, lifecycle_ids: list[int], as_of: int) -> dict[int, object]:
    return {row.lifecycle_id: row for row in _latest_pools(session, as_of, lifecycle_ids, table=FIXTURE)}


def _legacy_points(session: Session, lifecycle_ids: list[int], as_of: int) -> dict[int, tuple]:
    rows = session.execute(
        _bound(
            f"""
            SELECT DISTINCT ON (snap.lifecycle_id)
                   snap.block_number, snap.lifecycle_id, snap.tao_reserve_rao,
                   snap.alpha_reserve_rao, snap.spot_price_rao, blk.block_time
            FROM {FIXTURE} AS snap
            JOIN btis.blocks AS blk ON blk.block_number = snap.block_number
            WHERE snap.lifecycle_id = ANY(CAST(:lifecycle_ids AS bigint[]))
              AND snap.block_number <= :as_of_block
            ORDER BY snap.lifecycle_id, snap.block_number DESC
            """
        ),
        {"lifecycle_ids": lifecycle_ids, "as_of_block": as_of},
    )
    return {
        int(row.lifecycle_id): (
            int(row.block_number),
            row.block_time,
            int(row.lifecycle_id),
            None if row.tao_reserve_rao is None else int(row.tao_reserve_rao),
            None if row.alpha_reserve_rao is None else int(row.alpha_reserve_rao),
            None if row.spot_price_rao is None else int(row.spot_price_rao),
        )
        for row in rows
    }


def _bound(sql: str):
    return text(sql).bindparams(
        bindparam("lifecycle_ids", type_=ARRAY(BigInteger())),
        bindparam("as_of_block", type_=BigInteger()),
    )


def _fixture(session: Session, origin: int) -> None:
    session.execute(
        text(
            f"""
            CREATE TEMP TABLE {FIXTURE} (
                LIKE btis.subnet_pool_snapshots INCLUDING DEFAULTS
            )
            """
        )
    )
    session.execute(text(f"ALTER TABLE {FIXTURE} ADD PRIMARY KEY (block_number, lifecycle_id)"))
    for offset in (0, 2, 5, 8):
        number = origin + offset
        session.execute(
            text(
                """
                INSERT INTO btis.blocks (block_number, block_hash, block_time, spec_version, source)
                VALUES (:number, :hash, :moment, 497, 'live')
                """
            ),
            {"number": number, "hash": f"0xpoollookup{number}", "moment": WHEN + timedelta(seconds=offset)},
        )
    rows = [
        (origin, A, None, Decimal(1), None, 1),
        (origin + 2, A, Decimal(5), Decimal(2), Decimal(3), 2),
        (origin + 5, A, Decimal(5), None, Decimal(4), 3),
        (origin + 8, A, None, Decimal(9), Decimal(9), 4),
        (origin, B, Decimal(0), Decimal(8), Decimal(8), 5),
        (origin + 5, B, Decimal(4), Decimal(8), None, 6),
        (origin + 2, C, None, None, None, None),
        (origin + 8, C, None, Decimal(1), None, 7),
        (origin + 8, D, Decimal(7), Decimal(7), Decimal(7), 8),
        (origin + 5, E, Decimal(99), Decimal(99), Decimal(99), 9),
        (origin, G, Decimal(15), Decimal(1), Decimal(25), 10),
        (origin + 100, ORPHAN, Decimal(11), Decimal(11), Decimal(11), 11),
    ]
    for block_number, lifecycle_id, tao, alpha, spot, fee in rows:
        session.execute(
            text(
                f"""
                INSERT INTO {FIXTURE}
                    (block_number, lifecycle_id, tao_reserve_rao, alpha_reserve_rao, spot_price_rao, fee_rate)
                VALUES (:block_number, :lifecycle_id, :tao, :alpha, :spot, :fee)
                """
            ),
            {
                "block_number": block_number,
                "lifecycle_id": lifecycle_id,
                "tao": tao,
                "alpha": alpha,
                "spot": spot,
                "fee": fee,
            },
        )
    session.flush()


def _origin(session: Session) -> int:
    current = session.scalar(text("SELECT COALESCE(MAX(block_number), 9000000) FROM btis.blocks"))
    return int(current) + 10


def _plan(engine, statement) -> str:
    explained = text("EXPLAIN " + statement.text).bindparams(
        bindparam("lifecycle_ids", type_=ARRAY(BigInteger())),
        bindparam("as_of_block", type_=BigInteger()),
    )
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text("SET LOCAL enable_seqscan = off"))
            connection.execute(text("SET LOCAL enable_bitmapscan = off"))
            lines = connection.execute(explained, {"lifecycle_ids": [1], "as_of_block": 1}).scalars()
            return "\n".join(lines)
        finally:
            transaction.rollback()


def _assert_new_partition_inherits(engine) -> None:
    name, start = _free_partition(engine)
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                text(
                    f"CREATE TABLE btis.{name} PARTITION OF btis.subnet_pool_snapshots "
                    f"FOR VALUES FROM ({start}) TO ({start + 1_000_000})"
                )
            )
            attached = connection.execute(
                text(
                    """
                    SELECT child.relname
                    FROM pg_inherits AS link
                    JOIN pg_class AS parent ON parent.oid = link.inhparent
                    JOIN pg_class AS child ON child.oid = link.inhrelid
                    JOIN pg_index AS leaf ON leaf.indexrelid = child.oid
                    JOIN pg_class AS tbl ON tbl.oid = leaf.indrelid
                    WHERE parent.relname = 'ix_subnet_pool_snapshots_lifecycle_block'
                      AND tbl.relname = :name
                      AND leaf.indisvalid
                    """
                ),
                {"name": name},
            ).scalar()
            assert attached
            definition = connection.execute(
                text("SELECT pg_get_indexdef(CAST(:reg AS regclass))"),
                {"reg": f"btis.{attached}"},
            ).scalar()
            assert "lifecycle_id" in definition
            assert "block_number DESC" in definition
        finally:
            transaction.rollback()


def _free_partition(engine) -> tuple[str, int]:
    with engine.connect() as connection:
        for start in range(13_000_000, 40_000_000, 1_000_000):
            name = f"subnet_pool_snapshots_b{start:010d}"
            exists = connection.execute(text("SELECT to_regclass(:name)"), {"name": f"btis.{name}"}).scalar()
            if exists is None:
                return name, start
    raise RuntimeError("no free pool snapshot partition range")


def _relation_size(engine) -> int:
    with engine.connect() as connection:
        size = connection.execute(text("SELECT pg_total_relation_size('btis.subnet_pool_snapshots')")).scalar()
    return int(size or 0)


def _parent_valid_engine(engine) -> bool:
    with engine.connect() as connection:
        return _parent_valid(connection)


def _parent_valid(connection) -> bool:
    row = connection.execute(
        text(
            """
            SELECT i.indisvalid
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            JOIN pg_index AS i ON i.indexrelid = c.oid
            WHERE n.nspname = 'btis' AND c.relname = 'ix_subnet_pool_snapshots_lifecycle_block'
            """
        )
    ).scalar()
    return bool(row)


def _autocommit(engine):
    return engine.execution_options(isolation_level="AUTOCOMMIT").connect()


def _session():
    engine = _engine()
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    return engine, connection, transaction, session


def _engine():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return create_engine(url, poolclass=NullPool)


def _same_points(actual: dict, legacy: dict) -> bool:
    if set(actual) != set(legacy):
        return False
    for lifecycle_id, row in actual.items():
        observed = (row.block_number, row.block_time, row.lifecycle_id, row.tao_reserve_rao, row.alpha_reserve_rao, row.spot_price_rao)
        if observed != legacy[lifecycle_id]:
            return False
    return True
