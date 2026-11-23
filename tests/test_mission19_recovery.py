"""Recovery time stays unevaluated. Job 109 is left unchanged. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.stress_intelligence import JOB_ID, RECOVERY_VERSION, record_recovery
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import CollectionJob

WHEN = datetime(2026, 11, 23, 13, 24, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_recovery_is_not_evaluated() -> None:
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
                job = session.get(CollectionJob, JOB_ID)
                assert job is not None and job.status == "paused" and int(job.cursor) == 9_543_714
                with pytest.raises(ConfigError, match="operator"):
                    record_recovery(session, "  ", WHEN)
                row = record_recovery(session, "research-operator", WHEN)
                again = record_recovery(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RECOVERY_VERSION
                assert row.job_id == JOB_ID and row.job_cursor == 9_543_714 and row.job_status == "paused"
                assert row.recovery_time == "NOT_EVALUATED" and row.fault_injected is False
                assert "historical_references" in row.evidence
                assert "no checkpoint was deleted" in row.evidence and "://" not in row.evidence
                stored = session.get(CollectionJob, JOB_ID)
                assert stored.status == "paused" and int(stored.cursor) == 9_543_714
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.stress_recoveries")).scalar_one() == 0
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert int(job.cursor) == 9_543_714 and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
