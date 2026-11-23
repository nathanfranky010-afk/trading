"""Data security stays NOT_EVALUATED. Writer DML is recorded. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.zero_trust import DATA_VERSION, record_data_security
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 43, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_data_security_stays_unevaluated() -> None:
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
                    record_data_security(session, "  ", WHEN)
                row = record_data_security(session, "research-operator", WHEN)
                again = record_data_security(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == DATA_VERSION and row.state == "NOT_EVALUATED"
                assert row.object_authorization is False and row.tamper_evidence is False and row.writer_dml is True
                assert row.login_attempts == 5 and row.lockout_minutes == 15 and row.session_hours == 12
                assert row.token_days == 90 and row.secure_cookie is False
                assert "object authorization absent" in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.security_data")).scalar_one() == 0
            privileges = connection.execute(
                text(
                    "SELECT privilege_type FROM information_schema.role_table_grants "
                    "WHERE grantee = 'btis_writer' AND table_schema = 'auth' AND table_name = 'users'"
                )
            ).scalars().all()
            assert {"SELECT", "INSERT", "UPDATE", "DELETE"} <= set(privileges)
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
