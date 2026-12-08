"""Pool-only backfill writes the requested netuids and resumes on its own job."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.collectors.blocks.catchup import gather_batch, provider_limits
from app.collectors.historical.blocks import POOL_KIND, _Life, _covers, pool_range_job, run_pool_range
from app.collectors.historical.jobs import create_job
from app.core.errors import ChainUnavailable, ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob, SubnetLifecycle, SubnetPoolSnapshot
from app.database.partitions import ensure_block_span
from app.workers.backfill import _parser, _pool_args, parse_netuids
from tests.isolation import hide_committed

WHEN = datetime(2026, 12, 7, tzinfo=timezone.utc)
START = 9_700_100
HOLE = 9_700_102
END = 9_700_104
RESUME = 9_700_200
LIMIT = 9_700_300


def test_netuids_accept_ranges_and_concurrency_caps_at_32() -> None:
    assert parse_netuids("129-135") == tuple(range(129, 136))
    assert parse_netuids("129,131") == (129, 131)
    assert parse_netuids("129-130, 132") == (129, 130, 132)
    with pytest.raises(ConfigError):
        parse_netuids("135-129")
    args = _parser().parse_args(["range", "--from", "1", "--to", "2", "--pools-only", "--netuids", "129-135"])
    assert args.concurrency == 16
    assert _pool_args(args) == tuple(range(129, 136))
    args.concurrency = 33
    with pytest.raises(ConfigError, match="32"):
        _pool_args(args)
    plain = _parser().parse_args(["range", "--from", "1", "--to", "2"])
    with pytest.raises(ConfigError, match="pools-only"):
        plain.netuids = "129"
        _pool_args(plain)


def test_a_lifecycle_covers_registration_through_its_end_block() -> None:
    life = _Life(1, 129, 100, 105)
    assert _covers(life, 100) and _covers(life, 105)
    assert not _covers(life, 99) and not _covers(life, 106)
    assert _covers(_Life(2, 130, 100, None), 10_000)


def test_only_requested_netuids_are_written_and_a_rerun_adds_nothing() -> None:
    engine = _prepare()
    reader = _Reader()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            connection.begin_nested()
            hide_committed(connection)
            ensure_block_span(connection, START, END + 1)
            _blocks(connection, [(START, 493), (START + 1, 493), (HOLE + 1, 494), (END, 494)])
            _life(connection, 129, HOLE + 1)
            _life(connection, 130, START)
            with Session(connection) as session:
                blocks_job = create_job(session, source="archive", kind="blocks", start_block=START, end_block=END)
                blocks_id = blocks_job.id
                job = pool_range_job(session, START, END, (129, 130))
                session.commit()
                job_id = job.id
            assert job_id != blocks_id
            done = asyncio.run(run_pool_range(reader, connection, job_id, concurrency=4, log_every=1, sleep=_nap))
            assert done.status == "completed"
            assert done.cursor == str(END + 1)
            assert reader.map_calls == 2
            assert reader.methods == {"get_all_dynamic_info", "current_alpha_price_all"}
            with Session(connection) as session:
                assert _pairs(session, START, END) == {
                    (START, 130),
                    (START + 1, 130),
                    (HOLE + 1, 129),
                    (HOLE + 1, 130),
                    (END, 129),
                    (END, 130),
                }
                assert session.get(CollectionJob, blocks_id).cursor == str(START)
                point = session.get(CollectionCheckpoint, f"pools_{job_id}")
                assert point.last_block == END and point.spec_version == 494
            calls = len(reader.calls)
            again = asyncio.run(run_pool_range(reader, connection, job_id, concurrency=4, sleep=_nap))
            assert again.status == "completed" and len(reader.calls) == calls
            with Session(connection) as session:
                second = pool_range_job(session, START, END, (129, 130))
                session.commit()
                second_id = second.id
            assert second_id != job_id
            asyncio.run(run_pool_range(reader, connection, second_id, concurrency=4, sleep=_nap))
            with Session(connection) as session:
                assert len(_pairs(session, START, END)) == 6
            transaction.rollback()
    finally:
        engine.dispose()


def test_the_cursor_resumes_after_a_transient_height() -> None:
    engine = _prepare()
    reader = _Reader(fail_at={RESUME + 1: ChainUnavailable("socket closed")})
    slept: list[float] = []

    async def nap(seconds: float) -> None:
        slept.append(seconds)

    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            connection.begin_nested()
            hide_committed(connection)
            ensure_block_span(connection, RESUME, RESUME + 3)
            _blocks(connection, [(RESUME, 493), (RESUME + 1, 493), (RESUME + 2, 493)])
            _life(connection, 131, RESUME)
            with Session(connection) as session:
                job = pool_range_job(session, RESUME, RESUME + 2, (131,))
                session.commit()
                job_id = job.id
            paused = asyncio.run(
                run_pool_range(reader, connection, job_id, concurrency=2, commit_every=1, retries=1, sleep=nap)
            )
            assert paused.status == "paused"
            assert paused.cursor == str(RESUME + 1)
            assert paused.last_error == "ChainUnavailable"
            assert slept
            with Session(connection) as session:
                assert _pairs(session, RESUME, RESUME + 2) == {(RESUME, 131)}
            reader.fail_at.clear()
            done = asyncio.run(run_pool_range(reader, connection, job_id, concurrency=2, commit_every=1, sleep=_nap))
            assert done.status == "completed"
            assert done.cursor == str(RESUME + 3)
            with Session(connection) as session:
                assert _pairs(session, RESUME, RESUME + 2) == {(RESUME, 131), (RESUME + 1, 131), (RESUME + 2, 131)}
                assert session.get(CollectionJob, job_id).kind == POOL_KIND
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_rate_limit_halves_concurrency() -> None:
    engine = _prepare()
    reader = _LimitReader()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            connection.begin_nested()
            hide_committed(connection)
            ensure_block_span(connection, LIMIT, LIMIT + 4)
            _blocks(connection, [(LIMIT + offset, 493) for offset in range(4)])
            _life(connection, 132, LIMIT)
            with Session(connection) as session:
                job = pool_range_job(session, LIMIT, LIMIT + 3, (132,))
                session.commit()
                job_id = job.id
            done = asyncio.run(run_pool_range(reader, connection, job_id, concurrency=4, sleep=_nap))
            assert done.status == "completed"
            assert reader.batches[0] == 4
            assert 2 in reader.batches
            assert max(reader.limits) >= 1
            with Session(connection) as session:
                assert len(_pairs(session, LIMIT, LIMIT + 3)) == 4
            transaction.rollback()
    finally:
        engine.dispose()
        assert provider_limits() == 0
        assert gather_batch() == 24


def _prepare():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database or ""
    if name == "btis" or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    from app.config.loader import project_root

    root = project_root()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def _blocks(connection, rows: list[tuple[int, int]]) -> None:
    with Session(connection) as session:
        for number, spec in rows:
            session.add(
                Block(
                    block_number=number,
                    block_hash=f"0x{number:064x}",
                    parent_hash=f"0x{(number - 1):064x}",
                    block_time=WHEN,
                    spec_version=spec,
                    extrinsic_count=0,
                    event_count=0,
                    source="backfill",
                )
            )
        session.commit()


def _life(connection, netuid: int, registered_at: int) -> None:
    with Session(connection) as session:
        session.add(
            SubnetLifecycle(
                netuid=netuid,
                registered_at_block=registered_at,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=9_676_671,
            )
        )
        session.commit()


def _pairs(session: Session, start: int, end: int) -> set[tuple[int, int]]:
    rows = session.execute(
        select(SubnetPoolSnapshot.block_number, SubnetLifecycle.netuid)
        .join(SubnetLifecycle, SubnetLifecycle.id == SubnetPoolSnapshot.lifecycle_id)
        .where(SubnetPoolSnapshot.block_number.between(start, end), SubnetLifecycle.netuid.in_((129, 130, 131, 132)))
    )
    return {(int(number), int(netuid)) for number, netuid in rows}


async def _nap(_seconds: float) -> None:
    return None


class _Reader:
    def __init__(self, fail_at: dict[int, BaseException] | None = None) -> None:
        self.fail_at = dict(fail_at or {})
        self.calls: list[tuple[str, int]] = []
        self.map_calls = 0
        self.methods: set[str] = set()

    async def runtime(self, api: str, method: str, params, height: int):
        self.calls.append((method, height))
        self.methods.add(method)
        failure = self.fail_at.get(height)
        if failure is not None and method == "get_all_dynamic_info":
            raise failure
        if method == "get_all_dynamic_info":
            return [
                {"netuid": 1, "tao_in": 9},
                {"netuid": 129, "tao_in": 10},
                {"netuid": 130, "tao_in": 11},
                {"netuid": 131, "tao_in": 12},
                {"netuid": 132, "tao_in": 13},
            ]
        if method == "current_alpha_price_all":
            return [
                {"netuid": 1, "price": 1},
                {"netuid": 129, "price": 5},
                {"netuid": 130, "price": 6},
                {"netuid": 131, "price": 7},
                {"netuid": 132, "price": 8},
            ]
        raise AssertionError(method)

    async def map(self, pallet: str, item: str, height: int):
        assert (pallet, item) == ("Swap", "FeeRate")
        self.map_calls += 1
        return [([129], 40), ([130], 33), ([131], 33), ([132], 33)]

    async def executing_spec(self, height: int):
        raise AssertionError("executing spec")

    async def block(self, height: int):
        raise AssertionError("block")

    async def events(self, height: int):
        raise AssertionError("events")


class _LimitReader(_Reader):
    def __init__(self) -> None:
        super().__init__()
        self.tripped = False
        self.batches: list[int] = []
        self.limits: list[int] = []

    async def runtime(self, api: str, method: str, params, height: int):
        self.batches.append(gather_batch())
        self.limits.append(provider_limits())
        if not self.tripped and method == "get_all_dynamic_info":
            self.tripped = True
            raise ChainUnavailable("historical_references")
        return await super().runtime(api, method, params, height)
