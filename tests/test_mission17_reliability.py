"""Reliability stores the lag and leaves latency unmeasured. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.reliability import RULE_VERSION, record_reliability
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import CollectionJob

WHEN = datetime(2026, 11, 23, 12, 36, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_reliability_records_the_stored_lag() -> None:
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
                job = session.get(CollectionJob, 109)
                assert job is not None and job.status == "paused" and job.cursor == "9543714"
                with pytest.raises(ConfigError, match="operator"):
                    record_reliability(session, "  ", WHEN)
                row = record_reliability(session, "research-operator", WHEN)
                again = record_reliability(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.lag_blocks == 2_904
                assert row.live_block == 9_558_473 and row.analytics_block == 9_555_569
                assert row.job_id == 109 and row.job_cursor == "9543714" and row.job_status == "paused"
                assert row.recovery_time == "NOT_EVALUATED" and row.latency_evidence == "not measured"
                assert row.target_ms is None
                assert any(character.isdigit() for character in row.latency_evidence) is False
                assert row.execution_enabled is False
                stored = session.get(CollectionJob, 109)
                assert stored is not None and stored.status == "paused" and stored.cursor == "9543714"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.reliability_readings")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
