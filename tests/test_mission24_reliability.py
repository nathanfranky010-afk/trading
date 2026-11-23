"""Reliability stays NOT_EVALUATED. Job 109 stays paused. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_agents import RELIABILITY_VERSION, record_reliability
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 8, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_reliability_stays_unevaluated() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as probe:
            before_checkpoints = probe.execute(text("SELECT count(*) FROM btis.collection_checkpoints")).scalar_one()
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                with pytest.raises(ConfigError, match="operator"):
                    record_reliability(session, "  ", WHEN)
                row = record_reliability(session, "research-operator", WHEN)
                again = record_reliability(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RELIABILITY_VERSION and row.state == "NOT_EVALUATED"
                assert row.job_id == 109 and row.job_cursor == "9544050" and row.job_status == "paused"
                assert row.fault_injected is False and row.worker_stopped is False
                assert row.checkpoint_rows == before_checkpoints
                assert "no fault was injected" in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
                assert connection.execute(text("SELECT count(*) FROM btis.collection_checkpoints")).scalar_one() == before_checkpoints
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.agent_reliability")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.collection_checkpoints")).scalar_one() == before_checkpoints
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
