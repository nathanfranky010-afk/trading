"""The paused archive job is recorded. No second backfill starts, and the write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import RECOVERY_VERSION, certify_recovery, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import CollectionJob

WHEN = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_paused_archive_job_is_recorded_and_not_restarted() -> None:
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
                with pytest.raises(ConfigError, match="registry"):
                    certify_recovery(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                before = session.scalar(select(func.count()).select_from(CollectionJob))
                job = session.get(CollectionJob, 109)
                assert job is not None
                cursor, status, error = job.cursor, job.status, job.last_error
                row = certify_recovery(session, "research-operator", WHEN)
                again = certify_recovery(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.state == "CONDITIONAL" and row.rule_version == RECOVERY_VERSION
                assert row.evidence == f"archive job 109 cursor {cursor} status {status}; historical_references; order restart NOT_EVALUATED"
                assert error is not None and "historical_references" in error
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(CollectionJob)) == before
                fresh = session.get(CollectionJob, 109)
                assert fresh.cursor == cursor and fresh.status == status
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
