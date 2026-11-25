"""Security handover stays FAIL. A clear scan is not a security certificate. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.project_closure import SECURITY_VERSION, record_closure_security
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 19, 45, tzinfo=timezone.utc)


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


def test_security_stays_failed() -> None:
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
                    record_closure_security(session, "  ", WHEN)
                row = record_closure_security(session, "research-operator", WHEN)
                again = record_closure_security(session, "research-operator", WHEN)
                assert again.id == row.id
                from app.backtesting.certification import PACKAGES
                assert PACKAGES == ("blockchain", "paper", "risk", "execution")
                assert row.rule_version == SECURITY_VERSION and row.state == "FAIL"
                assert row.gap_after_block == 9544049 and row.gap_blocks == 5301
                assert row.approval_checked is False and row.scan_clear is True
                assert "a clear scan is not a security certificate" in row.evidence
                assert "CERTIFIED" not in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            _finish(connection, "closure_security")
    finally:
        engine.dispose()
