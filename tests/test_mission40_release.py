"""The release stays not_authorized. The observed commit is not frozen. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.project_closure import RELEASE_VERSION, record_closure_release
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 19, 47, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _finish(connection, table: str) -> None:
    assert connection.execute(text(f"SELECT count(*) FROM btbs.{table}")).scalar_one() == 0
    assert connection.execute(text("SELECT count(*) FROM btbs.platform_decisions")).scalar_one() == 0
    assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'VALIDATED'")).scalar_one() == 0
    assert "ResearchApproval" not in (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")
    job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
    assert job.cursor == "9544050" and job.status == "paused"
    assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0337_runtime_decoder_status"


def test_release_stays_unauthorized() -> None:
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
                    record_closure_release(session, "  ", WHEN)
                row = record_closure_release(session, "research-operator", WHEN)
                again = record_closure_release(session, "research-operator", WHEN)
                assert again.id == row.id
                import subprocess
                commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project_root(), text=True).strip()
                clean = subprocess.check_output(["git", "status", "--short"], cwd=project_root(), text=True).strip() == ""
                assert row.rule_version == RELEASE_VERSION and row.state == "not_authorized"
                assert row.commit == commit and row.worktree_clean is clean and row.frozen is False
                assert row.lockfile_present is False and row.dependency_pin == "bittensor==11.3.0"
                assert row.package_version == "0.1.0" and row.migration_version == "0337_runtime_decoder_status"
                assert "does not freeze a release" in row.evidence
                assert "CERTIFIED" not in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            _finish(connection, "closure_release")
    finally:
        engine.dispose()
