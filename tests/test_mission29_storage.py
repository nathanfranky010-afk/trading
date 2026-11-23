"""Storage stays NOT_EVALUATED. No index or setting is changed. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.performance_engineering import STORAGE_VERSION, record_storage
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 58, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_storage_stays_unevaluated() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                with pytest.raises(ConfigError, match="operator"):
                    record_storage(session, "  ", WHEN)
                row = record_storage(session, "research-operator", WHEN)
                again = record_storage(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == STORAGE_VERSION and row.state == "NOT_EVALUATED"
                measured = connection.execute(text("SELECT pg_database_size(current_database())")).scalar_one()
                assert row.database_bytes == measured and row.database_bytes > 4_767_264_091
                assert row.largest_schema == "btis" and row.largest_relation == "subnet_pool_snapshots_b0009000000"
                assert row.largest_bytes == 2_259_542_016 and row.index_count > 679
                assert row.shared_buffers_8kb == 16_384
                assert row.analyze_present is False and row.index_created is False and row.shared_buffers_changed is False
                assert "shared buffers were not changed" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.performance_storage")).scalar_one() == 0
            assert connection.execute(text("SELECT setting FROM pg_settings WHERE name = 'shared_buffers'")).scalar_one() == "16384"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
