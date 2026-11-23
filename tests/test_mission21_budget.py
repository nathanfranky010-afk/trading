"""No research budget is stored. A retry does not record a spend. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_orchestration import RESOURCE_VERSION, record_budget
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import ResearchBudget

WHEN = datetime(2026, 11, 23, 14, 3, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_resource_budget_stays_empty() -> None:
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
                    record_budget(session, "  ", WHEN)
                row = record_budget(session, "research-operator", WHEN)
                again = record_budget(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RESOURCE_VERSION and row.state == "not_budgeted"
                assert row.experiment_limit is None and row.concurrency is None
                assert row.memory_bytes is None and row.storage_bytes is None and row.timeout_seconds is None
                assert row.spent_trials is None
                assert row.job_id == 109 and row.job_cursor == "9543714" and row.job_status == "paused"
                assert "no spend is stored" in row.evidence and "a retry returns the stored row" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
                assert session.scalar(select(func.count()).select_from(ResearchBudget)) == 1
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_budgets")).scalar_one() == 0
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9543714" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
