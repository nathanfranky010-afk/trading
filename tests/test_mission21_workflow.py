"""The research workflow stays unscheduled. No job is inserted. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_orchestration import STEPS, WORKFLOW_VERSION, record_workflow
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 14, 0, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_workflow_is_not_scheduled() -> None:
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
                    record_workflow(session, "  ", WHEN)
                row = record_workflow(session, "research-operator", WHEN)
                again = record_workflow(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == WORKFLOW_VERSION and row.state == "not_scheduled"
                assert row.steps == STEPS and row.scheduled_jobs == 0
                assert row.dataset_constructed is False and row.search_run is False
                assert row.backtest_started is False and row.walk_forward_run is False
                assert "scheduled jobs 0" in row.evidence and "search not run" in row.evidence
                assert "walk-forward not run" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_workflows")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_optimization_trials")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_validation_folds")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.collection_jobs")).scalar_one() == 1
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9543714" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
