"""Capacity stays NOT_EVALUATED. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.service_reliability import CAPACITY_VERSION, record_capacity_reading
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 20, 34, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_capacity_stays_unevaluated() -> None:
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
                    record_capacity_reading(session, "  ", WHEN)
                row = record_capacity_reading(session, "research-operator", WHEN)
                again = record_capacity_reading(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == CAPACITY_VERSION
                assert row.state == "NOT_EVALUATED"
                assert row.statements_present is False and row.io_timing_on is False and row.percentile is None
                assert "://" not in row.evidence and "CERTIFIED" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.reliability_capacity")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT to_regclass('pg_stat_statements')")).scalar_one() is None
            assert connection.execute(text("SELECT current_setting('track_io_timing')")).scalar_one() == "off"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0337_runtime_decoder_status"
    finally:
        engine.dispose()
