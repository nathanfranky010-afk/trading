"""Phase 03 exit criteria against a disposable database whose name ends in `_test`."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.database.models import Base

RAO_20 = Decimal("10000000000000000000")
VOLUME_U128 = Decimal(2**128 - 1)
BLOCK_NUMBER = 9_541_273
WHEN = datetime(2026, 11, 19, 14, 37, 12, tzinfo=timezone.utc)

EXPECTED_TABLES = {
    "blocks",
    "extrinsics",
    "blockchain_events",
    "subnet_lifecycles",
    "subnets",
    "subnet_metadata_history",
    "subnet_snapshots",
    "subnet_pool_snapshots",
    "alpha_price_history",
    "tao_price_history",
    "market_transactions",
    "market_candles",
    "wallet_addresses",
    "wallet_balance_snapshots",
    "wallet_transactions",
    "wallet_stake_positions",
    "capital_flows",
    "subnet_emissions",
    "technical_indicators",
    "whale_events",
    "market_anomalies",
    "trading_features",
    "collection_checkpoints",
    "runtime_upgrades",
    "collection_jobs",
    "data_quality_reports",
    "data_quality_issues",
    "system_health",
    "market_overviews",
    "subnet_analysis_snapshots",
    "liquidity_estimates",
    "subnet_correlations",
    "market_regimes",
    "opportunity_scores",
    "score_components",
    "analysis_alerts",
    "alert_deliveries",
}


def _require_test_database(url: str) -> str:
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def _alembic(url: str) -> Config:
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


pytestmark = pytest.mark.skipif(
    not os.environ.get("BTIS_TEST_DATABASE_URL"),
    reason="BTIS_TEST_DATABASE_URL is not set",
)


def test_phase03_schema_exit_criteria() -> None:
    migrate_url = _require_test_database(os.environ["BTIS_TEST_DATABASE_URL"])
    reader_url = os.environ.get("BTIS_TEST_READER_DATABASE_URL", "")
    if not reader_url:
        pytest.fail("BTIS_TEST_READER_DATABASE_URL is not set")
    _require_test_database(reader_url)
    cfg = _alembic(migrate_url)
    command.upgrade(cfg, "head")
    engine = create_engine(migrate_url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            rows = connection.execute(
                text(
                    "SELECT c.relname FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'btis' AND c.relkind IN ('r', 'p')"
                )
            )
            names = {row.relname for row in rows}
            assert EXPECTED_TABLES <= names
            assert set(Base.metadata.tables) == {f"btis.{name}" for name in EXPECTED_TABLES}

            connection.execute(
                text(
                    "INSERT INTO btis.blocks "
                    "(block_number, block_hash, parent_hash, block_time, spec_version, "
                    "extrinsic_count, event_count, source) "
                    "VALUES (:block_number, :block_hash, :parent_hash, :block_time, 491, 0, 1, 'live')"
                ),
                {
                    "block_number": BLOCK_NUMBER,
                    "block_hash": "0x55bdc1c30917dd69bf6ab82264c9f39c4c89ad6af40256ea24e8b99c253a8bfd",
                    "parent_hash": "0x2ede03f590b75e0de43ae676b3cecbe9ed87ac4fe14acfeb0ca8329a55318f44",
                    "block_time": WHEN,
                },
            )
            lifecycle_id = connection.execute(
                text(
                    "INSERT INTO btis.subnet_lifecycles "
                    "(netuid, registered_at_block, mechanism, market_kind, first_seen_block) "
                    "VALUES (1, 1497824, 1, 'alpha_amm', :block_number) RETURNING id"
                ),
                {"block_number": BLOCK_NUMBER},
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO btis.subnet_pool_snapshots "
                    "(block_number, lifecycle_id, tao_reserve_rao, volume_counter) "
                    "VALUES (:block_number, :lifecycle_id, :tao, :volume)"
                ),
                {
                    "block_number": BLOCK_NUMBER,
                    "lifecycle_id": lifecycle_id,
                    "tao": RAO_20,
                    "volume": VOLUME_U128,
                },
            )
            stored = connection.execute(
                text(
                    "SELECT tao_reserve_rao, volume_counter FROM btis.subnet_pool_snapshots "
                    "WHERE block_number = :block_number"
                ),
                {"block_number": BLOCK_NUMBER},
            ).one()
            assert stored.tao_reserve_rao == RAO_20
            assert stored.volume_counter == VOLUME_U128

            connection.execute(
                text(
                    "UPDATE btis.subnet_pool_snapshots SET tao_reserve_rao = NULL "
                    "WHERE block_number = :block_number"
                ),
                {"block_number": BLOCK_NUMBER},
            )
            assert (
                connection.execute(
                    text(
                        "SELECT tao_reserve_rao FROM btis.subnet_pool_snapshots "
                        "WHERE block_number = :block_number"
                    ),
                    {"block_number": BLOCK_NUMBER},
                ).scalar_one()
                is None
            )

            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "UPDATE btis.subnet_pool_snapshots SET tao_reserve_rao = -1 "
                            "WHERE block_number = :block_number"
                        ),
                        {"block_number": BLOCK_NUMBER},
                    )

            connection.execute(
                text(
                    "INSERT INTO btis.blockchain_events "
                    "(block_number, event_index, phase, module, event_name, attributes, attribute_shape) "
                    "VALUES (:block_number, 0, 'ApplyExtrinsic', 'SubtensorModule', 'StakeAdded', "
                    "'[]'::jsonb, 'tuple')"
                ),
                {"block_number": BLOCK_NUMBER},
            )
            second = connection.execute(
                text(
                    "INSERT INTO btis.blockchain_events "
                    "(block_number, event_index, phase, module, event_name, attributes, attribute_shape) "
                    "VALUES (:block_number, 0, 'ApplyExtrinsic', 'SubtensorModule', 'StakeAdded', "
                    "'[]'::jsonb, 'tuple') "
                    "ON CONFLICT (block_number, event_index) DO NOTHING"
                ),
                {"block_number": BLOCK_NUMBER},
            )
            count = connection.execute(
                text(
                    "SELECT count(*) FROM btis.blockchain_events "
                    "WHERE block_number = :block_number AND event_index = 0"
                ),
                {"block_number": BLOCK_NUMBER},
            ).scalar_one()
            assert second.rowcount == 0
            assert count == 1

        reader = create_engine(reader_url, poolclass=NullPool)
        try:
            with reader.begin() as connection:
                with pytest.raises(ProgrammingError):
                    connection.execute(
                        text(
                            "INSERT INTO btis.blocks "
                            "(block_number, block_hash, parent_hash, block_time, spec_version, "
                            "extrinsic_count, event_count, source) "
                            "VALUES (1, '0xaa', '0xbb', :block_time, 491, 0, 0, 'live')"
                        ),
                        {"block_time": WHEN},
                    )
        finally:
            reader.dispose()

        command.downgrade(cfg, "base")
        with engine.connect() as connection:
            present = connection.execute(
                text("SELECT 1 FROM information_schema.schemata WHERE schema_name = 'btis'")
            ).scalar_one_or_none()
        assert present is None
        command.upgrade(cfg, "head")
        with engine.connect() as connection:
            restored = connection.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'btis' AND table_name = 'subnet_pool_snapshots'"
                )
            ).scalar_one()
        assert restored == 1
    finally:
        engine.dispose()
