"""Preflight stays FAIL. No worker is started. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.paper_release import PREFLIGHT_VERSION, record_preflight
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 14, 26, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_preflight_stays_fail() -> None:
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
                    record_preflight(session, "  ", WHEN)
                row = record_preflight(session, "research-operator", WHEN)
                again = record_preflight(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == PREFLIGHT_VERSION and row.state == "FAIL"
                assert row.gap_after_block == 9_543_713 and row.gap_blocks == 5_637
                assert row.runtime_reaches_493 is False and row.lag_blocks == 2_904
                assert row.job_id == 109 and row.job_cursor == "9543714" and row.job_status == "paused"
                assert row.code_hash_status == "unverifiable" and row.worker_started is False
                assert "no row reaches spec 493" in row.evidence
                assert "governance_gate FAIL" in row.evidence
                assert "live execution is not authorized" in row.evidence
                assert "no worker was started" in row.evidence
                assert "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.paper_release_preflights")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.collection_jobs")).scalar_one() == 1
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9543714" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
