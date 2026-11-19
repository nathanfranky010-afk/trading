"""Schema btss upgrades and downgrades on the test database. Production is not touched."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from app.config.loader import project_root

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _alembic(url: str) -> Config:
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_btss_schema_round_trip() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    cfg = _alembic(url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            assert revision == "0004_btss_schema"
            connection.rollback()
            transaction = connection.begin()
            lifecycle_id = connection.execute(
                text(
                    "INSERT INTO btis.subnet_lifecycles "
                    "(netuid, registered_at_block, mechanism, market_kind, first_seen_block) "
                    "VALUES (221, 1, 1, 'alpha_amm', 1) RETURNING id"
                )
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO btss.strategies (id, name, status, validation_status) "
                    "VALUES ('unconfigured', 'unconfigured', 'RESEARCH', 'UNVALIDATED')"
                )
            )
            version_id = connection.execute(
                text(
                    "INSERT INTO btss.strategy_versions "
                    "(strategy_id, version, code_hash, config_hash, created_at) "
                    "VALUES ('unconfigured', '0', 'code', 'config-empty', :created_at) RETURNING id"
                ),
                {"created_at": WHEN},
            ).scalar_one()
            run_id = connection.execute(
                text(
                    "INSERT INTO btss.strategy_runs "
                    "(version_id, evaluated_at, watermark_block, status) "
                    "VALUES (:version_id, :evaluated_at, 10, 'completed') RETURNING id"
                ),
                {"version_id": version_id, "evaluated_at": WHEN},
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO btss.strategy_signals ("
                    "signal_id, run_id, version_id, lifecycle_id, netuid, action, "
                    "score_is_probability, as_of_block, as_of, data_quality, "
                    "validation_status, execution_enabled, input_version"
                    ") VALUES ("
                    "'sig-1', :run_id, :version_id, :lifecycle_id, 221, 'BLOCKED', "
                    "false, 10, :as_of, 'INCOMPLETE_QUOTE', 'UNVALIDATED', false, 'v0'"
                    ")"
                ),
                {"run_id": run_id, "version_id": version_id, "lifecycle_id": lifecycle_id, "as_of": WHEN},
            )
            with pytest.raises(IntegrityError):
                connection.execute(
                    text(
                        "INSERT INTO btss.strategy_signals ("
                        "signal_id, run_id, version_id, lifecycle_id, netuid, action, "
                        "score_is_probability, as_of_block, as_of, data_quality, "
                        "validation_status, execution_enabled, input_version"
                        ") VALUES ("
                        "'sig-2', :run_id, :version_id, :lifecycle_id, 221, 'BUY', "
                        "false, 10, :as_of, 'INCOMPLETE_QUOTE', 'UNVALIDATED', true, 'v1'"
                        ")"
                    ),
                    {"run_id": run_id, "version_id": version_id, "lifecycle_id": lifecycle_id, "as_of": WHEN},
                )
            transaction.rollback()
        command.downgrade(cfg, "0003_btas_contracts")
        with engine.connect() as connection:
            btss = connection.execute(
                text("SELECT 1 FROM information_schema.schemata WHERE schema_name = 'btss'")
            ).scalar_one_or_none()
            blocks = connection.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'btis' AND table_name = 'blocks'"
                )
            ).scalar_one()
        assert btss is None
        assert blocks == 1
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()
