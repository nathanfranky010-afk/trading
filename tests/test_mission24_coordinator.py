"""The coordinator stays unscheduled. Job 109 stays paused. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_agents import COORDINATOR_VERSION, record_coordinator
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 16, 57, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_coordinator_is_not_scheduled() -> None:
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
                    record_coordinator(session, "  ", WHEN)
                row = record_coordinator(session, "research-operator", WHEN)
                again = record_coordinator(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == COORDINATOR_VERSION and row.state == "not_scheduled"
                assert row.tasks == 0 and row.graph_edges == 0 and row.scheduled_jobs == 0
                assert row.privilege_escalated is False
                assert row.job_id == 109 and row.job_cursor == "9544050" and row.job_status == "paused"
                assert "no privilege was escalated" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.agent_coordinators")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.agent_contracts")).scalar_one() == 0
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
