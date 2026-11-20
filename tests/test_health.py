"""Health samples and log redaction. The database case rolls back."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from isolation import hide_committed
from app.config.loader import project_root
from app.core.redaction import redact
from app.database.models import SystemHealth
from app.monitoring.health import next_sample, probe_database, write_sample

FIXTURE = project_root() / "tests" / "fixtures" / "logs" / "userinfo.txt"
WHEN = datetime(2026, 11, 19, 16, 40, tzinfo=timezone.utc)


def test_log_fixture_userinfo_is_redacted() -> None:
    hidden = redact(FIXTURE.read_text(encoding="utf-8"))
    assert "s3cret-token" not in hidden
    assert "hunter2" not in hidden
    assert "btis_writer:***@" in hidden
    assert "ops:***@" in hidden


def test_two_failed_pings_mark_the_database_down() -> None:
    first = next_sample(0, False, "OperationalError")
    second = next_sample(first.consecutive_failures, False, "OperationalError")
    assert first.database_ok is False
    assert second.database_ok is False
    assert second.alert is True
    refused, error = probe_database("postgresql+psycopg://btis_reader@127.0.0.1:1/btis_test")
    assert refused is False
    assert error


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_failed_samples_are_stored() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, analytics=True)
            session = Session(bind=connection)
            failures = 0
            for offset in range(2):
                sample = next_sample(failures, False, "OperationalError")
                failures = sample.consecutive_failures
                write_sample(
                    session,
                    sample,
                    process="live",
                    sampled_at=WHEN + timedelta(seconds=30 * offset),
                )
            rows = session.scalars(select(SystemHealth).order_by(SystemHealth.sampled_at)).all()
            assert len(rows) == 2
            assert rows[0].database_ok is False
            assert rows[1].database_ok is False
            transaction.rollback()
    finally:
        engine.dispose()
