"""A collection retry is recorded, a crash rolls it back, and a later database ping recovers."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.collectors.historical.jobs import create_job, mark_blocked, schedule_retry
from app.config.loader import environment_value, project_root
from app.core.errors import ChainUnavailable
from app.database.models import CollectionJob
from app.monitoring.health import evaluate, next_sample

WHEN = datetime(2026, 11, 22, 21, 30, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_failed_ping_recovers_on_the_next_success() -> None:
    failed = next_sample(0, False, "OperationalError")
    again = next_sample(failed.consecutive_failures, False, "OperationalError")
    recovered = next_sample(again.consecutive_failures, True, None)
    assert again.alert is True
    assert recovered.database_ok is True
    assert recovered.consecutive_failures == 0
    assert recovered.alert is False


def test_a_job_retry_is_recorded_and_a_crash_removes_it() -> None:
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
                job = create_job(session, source="backfill", kind="m11-gap", start_block=1, end_block=2)
                job.attempt = 1
                schedule_retry(job, ChainUnavailable("rate limit"), now=WHEN, jitter=0)
                assert job.status == "paused"
                assert job.last_error == "ChainUnavailable: rate limit"
                assert job.next_run_at == WHEN + timedelta(seconds=1)
                job.attempt = 3
                schedule_retry(job, ChainUnavailable("rate limit"), now=WHEN, jitter=0)
                assert job.next_run_at == WHEN + timedelta(seconds=4)
                assert session.scalar(select(func.count()).select_from(CollectionJob).where(CollectionJob.kind == "m11-gap")) == 1
                mark_blocked(job, "unsupported spec")
                assert job.status == "blocked" and job.next_run_at is None
                names = [alert.name for alert in evaluate(session, now=WHEN, disk_free_bytes=None)]
                assert "job_blocked" in names
                with pytest.raises(RuntimeError, match="crash"):
                    with session.begin_nested():
                        job.status = "paused"
                        job.last_error = "rolled back"
                        session.flush()
                        raise RuntimeError("crash")
                session.expire(job)
                assert job.status == "blocked"
                assert job.last_error == "unsupported spec"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btis.collection_jobs WHERE kind = 'm11-gap'")).scalar_one() == 0
    finally:
        engine.dispose()
