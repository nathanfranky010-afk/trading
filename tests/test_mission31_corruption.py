"""The corruption test stays not_run. A clear scan is not a corruption test. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import signing_offenders
from app.backtesting.historical_integrity import CORRUPTION_VERSION, record_corruption
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 18, 42, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_corruption_stays_unrun() -> None:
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
                assert signing_offenders() == []
                with pytest.raises(ConfigError, match="operator"):
                    record_corruption(session, "  ", WHEN)
                row = record_corruption(session, "research-operator", WHEN)
                again = record_corruption(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == CORRUPTION_VERSION and row.state == "not_run"
                assert row.scan_clear is True and row.injection_run is False and row.stress_run is False
                assert row.rows_deleted == 0 and "not a corruption test" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.data_corruptions")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.data_quality_issues WHERE status = 'quarantined'")).scalar_one() == 2459
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
