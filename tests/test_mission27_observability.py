"""Recovery observability stays unknown. Missing telemetry is not success. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.disaster import OBSERVATION_VERSION, record_recovery_observability
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 35, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_recovery_observability_stays_unknown() -> None:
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
                    record_recovery_observability(session, "  ", WHEN)
                row = record_recovery_observability(session, "research-operator", WHEN)
                again = record_recovery_observability(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == OBSERVATION_VERSION and row.state == "unknown"
                assert row.telemetry_rows == 0 and row.trace_ids == 0
                assert row.rpo is None and row.rto is None
                assert "missing telemetry is not a successful restore" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.recovery_observations")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.telemetry_contracts")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
