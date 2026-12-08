"""Live discovery opens a lifecycle for a new netuid and does not duplicate it."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from isolation import hide_committed

from app.collectors.blocks.decode import BlockBundle, PoolView, RawEvent
from app.collectors.blocks.store import _drop_warned, note_dropped_pool
from app.collectors.historical.blocks import _store
from app.collectors.subnets.follow import DiscoverySchedule, discover_if_due, discovery_reason
from app.config.loader import project_root
from app.database.models import CollectionJob, SubnetLifecycle, SubnetPoolSnapshot
from app.database.partitions import ensure_block_span

HEIGHT = 9_676_700
REOPEN = 9_676_701
WHEN = datetime(2026, 12, 7, tzinfo=timezone.utc)


def test_events_discover_immediately_and_a_missing_pool_waits() -> None:
    assert discovery_reason(has_event=True, missing=[], block=10, last_discovery_block=10, every=50) == "event"
    assert discovery_reason(has_event=False, missing=[129], block=10, last_discovery_block=None, every=50) == "pool"
    assert discovery_reason(has_event=False, missing=[129], block=40, last_discovery_block=10, every=50) is None
    assert discovery_reason(has_event=False, missing=[129], block=60, last_discovery_block=10, every=50) == "pool"
    assert discovery_reason(has_event=False, missing=[], block=100, last_discovery_block=None, every=50) is None


def test_a_dropped_pool_warning_is_quiet_for_fifty_blocks(caplog) -> None:
    _drop_warned.clear()
    with caplog.at_level("WARNING", logger="btis.collectors"):
        note_dropped_pool(129, 100)
        note_dropped_pool(129, 120)
        note_dropped_pool(129, 150)
        note_dropped_pool(130, 120)
    messages = [record.message for record in caplog.records]
    assert messages == [
        "pool dropped; netuid 129 has no open lifecycle at block 100",
        "pool dropped; netuid 129 has no open lifecycle at block 150",
        "pool dropped; netuid 130 has no open lifecycle at block 120",
    ]


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database or ""
    if not name.endswith("_test") or name == "btis":
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_a_new_netuid_is_opened_once_and_reregistration_replaces_it(monkeypatch) -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection)
            ensure_block_span(connection, HEIGHT, REOPEN + 1)
            _insert_block(connection, HEIGHT)
            _insert_block(connection, REOPEN)
            session = Session(bind=connection, join_transaction_mode="create_savepoint")

            def bound(*_args, **_kwargs):
                return Session(bind=connection, join_transaction_mode="create_savepoint")

            monkeypatch.setattr("app.collectors.subnets.follow.Session", bound)
            reader = _Reader()
            bundle = _bundle(HEIGHT, event=True)
            import asyncio

            found = asyncio.run(discover_if_due(reader, engine, [bundle], DiscoverySchedule()))
            session.expire_all()
            assert found is True
            assert reader.calls == 1
            opened = _open(session, 129)
            assert opened is not None and opened.market_kind == "alpha_amm"
            assert session.get(SubnetPoolSnapshot, (HEIGHT, opened.id)) is not None
            again = asyncio.run(discover_if_due(reader, engine, [bundle], DiscoverySchedule()))
            session.expire_all()
            assert again is True
            assert _count(session, 129) == 1

            job = CollectionJob(source="archive", kind="blocks", start_block=HEIGHT, end_block=HEIGHT, status="running", attempt=1)
            session.add(job)
            session.flush()
            assert _store(session, job, _bundle(HEIGHT, event=False)) == "duplicate"
            assert _count(session, 129) == 1

            reader.present = False
            closed = _bundle(HEIGHT, event=True)
            closed.events[0].event_name = "NetworkRemoved"
            asyncio.run(discover_if_due(reader, engine, [closed], DiscoverySchedule()))
            session.expire_all()
            ended = session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.netuid == 129)).one()
            assert ended.ended_block == HEIGHT
            assert ended.end_reason == "absent_from_networks_added"

            reader.present = True
            reader.registered_at = 2_000_000
            reopened = _bundle(REOPEN, event=True)
            asyncio.run(discover_if_due(reader, engine, [reopened], DiscoverySchedule()))
            session.expire_all()
            rows = session.scalars(
                select(SubnetLifecycle).where(SubnetLifecycle.netuid == 129).order_by(SubnetLifecycle.id)
            ).all()
            assert len(rows) == 2
            assert rows[0].ended_block == HEIGHT
            assert rows[1].ended_block is None
            assert rows[1].registered_at_block == 2_000_000
            assert session.get(SubnetPoolSnapshot, (REOPEN, rows[1].id)) is not None
            transaction.rollback()
    finally:
        engine.dispose()


class _Reader:
    def __init__(self) -> None:
        self.calls = 0
        self.registered_at = 1_129
        self.present = True

    async def map(self, pallet: str, item: str, height: int):
        assert pallet == "SubtensorModule"
        if item == "NetworksAdded":
            self.calls += 1
            rows = [(0, True)]
            if self.present:
                rows.append((129, True))
            return rows
        if item == "NetworkRegisteredAt":
            return [(0, 0), (129, self.registered_at)]
        if item == "SubnetMechanism":
            return [(0, 0), (129, 1)]
        return []

    async def runtime(self, api: str, method: str, params, height: int):
        return []


def _bundle(number: int, *, event: bool) -> BlockBundle:
    events = []
    if event:
        events.append(
            RawEvent(
                event_index=0,
                extrinsic_index=None,
                phase="initialization",
                module="SubtensorModule",
                event_name="NetworkAdded",
                attributes=[129],
                attribute_shape="tuple",
            )
        )
    return BlockBundle(
        number=number,
        block_hash=f"0x{number:064x}",
        parent_hash=f"0x{(number - 1):064x}",
        block_time=WHEN,
        spec_version=493,
        extrinsics=[],
        events=events,
        pools=[PoolView(netuid=129, dynamic_info={"tao_in": 1_000}, spot_price_rao=5_000_000, fee_rate=33)],
    )


def _insert_block(connection, number: int) -> None:
    connection.execute(
        text(
            "INSERT INTO btis.blocks "
            "(block_number, block_hash, parent_hash, block_time, spec_version, "
            "extrinsic_count, event_count, source) "
            "VALUES (:number, :block_hash, :parent_hash, '2026-12-07T00:00:00Z', 493, 0, 0, 'live')"
        ),
        {"number": number, "block_hash": f"0x{number:064x}", "parent_hash": f"0x{(number - 1):064x}"},
    )


def _open(session: Session, netuid: int) -> SubnetLifecycle | None:
    return session.scalars(
        select(SubnetLifecycle).where(SubnetLifecycle.netuid == netuid, SubnetLifecycle.ended_block.is_(None))
    ).one_or_none()


def _count(session: Session, netuid: int) -> int:
    return int(
        session.scalar(select(func.count()).select_from(SubnetLifecycle).where(SubnetLifecycle.netuid == netuid)) or 0
    )
