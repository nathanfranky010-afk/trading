"""Ingestion capacity stays FAIL. Throughput stays empty. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.performance_engineering import INGESTION_VERSION, record_ingestion_capacity
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 59, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_ingestion_capacity_stays_failed() -> None:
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
                    record_ingestion_capacity(session, "  ", WHEN)
                row = record_ingestion_capacity(session, "research-operator", WHEN)
                again = record_ingestion_capacity(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == INGESTION_VERSION and row.state == "FAIL"
                assert row.gap_after_block == 9_544_049 and row.gap_blocks == 5_301 and row.throughput is None
                assert row.batch_size == 24 and row.commits_per_block == 1
                assert row.job_id == 109 and row.job_cursor == "9544050" and row.job_status == "paused"
                assert "throughput empty" in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.performance_ingestion")).scalar_one() == 0
            job = connection.execute(text("SELECT status, cursor FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.status == "paused" and job.cursor == "9544050"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
