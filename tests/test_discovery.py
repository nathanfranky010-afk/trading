"""Lifecycle discovery. The database case uses btis_test and rolls back."""

from __future__ import annotations

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.collectors.subnets import apply_discovery, read_subnet_observations
from app.collectors.subnets.decode import decode_chain_text
from app.collectors.subnets.discover import SubnetObservation, market_kind
from app.config.loader import project_root
from app.database.models import SubnetLifecycle, SubnetMetadataHistory

HEIGHT = 9_541_273
REMOVED = 9_541_274
REOPENED = 9_541_275


def test_root_is_not_an_alpha_market() -> None:
    assert market_kind(0, 0) == "root"
    assert market_kind(1, 1) == "alpha_amm"


def test_symbol_bytes_decode_to_the_netuid_1_symbol() -> None:
    assert decode_chain_text([206, 177]) == "α"


def test_false_networks_added_rows_are_not_opened() -> None:
    class Reader:
        async def map(self, pallet: str, item: str, height: int):
            assert pallet == "SubtensorModule"
            assert height == HEIGHT
            if item == "NetworksAdded":
                return [(0, True), (1, True), (200, False)]
            if item == "NetworkRegisteredAt":
                return [(0, 0), (1, 1_497_824)]
            if item == "SubnetMechanism":
                return [(0, 0), (1, 1)]
            if item == "TokenSymbol":
                return [(1, [206, 177])]
            if item == "SubnetIdentitiesV3":
                return [(1, {"subnet_name": "Apex"})]
            return []

        async def runtime(self, api: str, method: str, params, height: int):
            assert api == "SubnetInfoRuntimeApi"
            assert method == "get_subnet_hyperparams_v3"
            assert params == [params[0]]
            return [{"name": "rho", "value": {"U16": 10}}]

    async def run():
        import asyncio

        return await read_subnet_observations(Reader(), height=HEIGHT, spec_version=491)

    import asyncio

    observations = asyncio.run(run())
    assert [item.netuid for item in observations] == [0, 1]
    assert observations[0].registered_at_block == 0
    assert observations[1].symbol == "α"
    assert observations[1].name == "Apex"
    assert observations[1].hyperparameters[0]["name"] == "rho"


def _observations(netuids: range | list[int], *, replaced: int | None = None, registered_at: int | None = None) -> list[SubnetObservation]:
    rows: list[SubnetObservation] = []
    for netuid in netuids:
        if netuid == 0:
            registered, mechanism = 0, 0
        elif netuid == replaced:
            registered, mechanism = registered_at, 1
        else:
            registered, mechanism = 1_000 + netuid, 1
        rows.append(
            SubnetObservation(
                netuid=netuid,
                registered_at_block=registered,
                mechanism=mechanism,
                spec_version=491,
                symbol="τ" if netuid == 0 else "α",
                name="root" if netuid == 0 else f"subnet-{netuid}",
                tempo=100 if netuid == 0 else 99,
                neuron_count=64,
                burn_rao=0 if netuid == 0 else 500_000,
                hyperparameters={"rho": 10},
            )
        )
    return rows


def _require_test_database(url: str) -> str:
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


pytestmark_db = pytest.mark.skipif(
    not os.environ.get("BTIS_TEST_DATABASE_URL"),
    reason="BTIS_TEST_DATABASE_URL is not set",
)


@pytest.mark.skipif(
    not os.environ.get("BTIS_TEST_DATABASE_URL"),
    reason="BTIS_TEST_DATABASE_URL is not set",
)
def test_discovery_opens_closes_and_reopens_lifecycles() -> None:
    url = _require_test_database(os.environ["BTIS_TEST_DATABASE_URL"])
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection)
            _insert_block(connection, HEIGHT)
            _insert_block(connection, REMOVED)
            _insert_block(connection, REOPENED)
            session = Session(bind=connection)
            apply_discovery(session, _observations(range(129)), HEIGHT)
            open_rows = session.scalars(
                select(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None))
            ).all()
            assert len(open_rows) == 129
            root = next(row for row in open_rows if row.netuid == 0)
            assert root.market_kind == "root"
            assert root.registered_at_block == 0
            assert root.mechanism == 0
            document = session.scalars(
                select(SubnetMetadataHistory).where(
                    SubnetMetadataHistory.lifecycle_id == root.id,
                    SubnetMetadataHistory.field_name == "hyperparameters",
                )
            ).one()
            assert document.new_value["spec_version"] == 491

            kept = [netuid for netuid in range(129) if netuid != 40]
            apply_discovery(session, _observations(kept), REMOVED)
            closed = session.scalars(
                select(SubnetLifecycle).where(SubnetLifecycle.netuid == 40)
            ).one()
            assert closed.ended_block == REMOVED
            assert closed.end_reason == "absent_from_networks_added"
            assert (
                session.scalars(
                    select(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None))
                ).all()
                .__len__()
                == 128
            )

            apply_discovery(
                session,
                _observations(range(129), replaced=40, registered_at=2_000_000),
                REOPENED,
            )
            rows = session.scalars(
                select(SubnetLifecycle).where(SubnetLifecycle.netuid == 40).order_by(SubnetLifecycle.id)
            ).all()
            assert len(rows) == 2
            assert rows[0].ended_block == REMOVED
            assert rows[0].registered_at_block == 1_040
            assert rows[1].ended_block is None
            assert rows[1].registered_at_block == 2_000_000
            assert rows[1].market_kind == "alpha_amm"
            transaction.rollback()
    finally:
        engine.dispose()


def _insert_block(connection, number: int) -> None:
    connection.execute(
        text(
            "INSERT INTO btis.blocks "
            "(block_number, block_hash, parent_hash, block_time, spec_version, "
            "extrinsic_count, event_count, source) "
            "VALUES (:number, :block_hash, :parent_hash, '2026-11-19T14:37:12Z', 491, 0, 0, 'live')"
        ),
        {
            "number": number,
            "block_hash": f"0x{number:064x}",
            "parent_hash": f"0x{(number - 1):064x}",
        },
    )
