"""Renewal stays a failure. An empty expiry is not a pass. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.maintenance import RULE_VERSION, renew
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btss import Strategy

WHEN = datetime(2026, 11, 23, 12, 28, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_renewal_stays_a_failure() -> None:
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
                    renew(session, "  ", WHEN)
                row = renew(session, "research-operator", WHEN)
                again = renew(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.state == "FAIL" and row.expires_at is None
                assert row.code_hash_status == "unverifiable"
                assert "controlled paper trading FAIL" in row.evidence
                assert "code hash unverifiable" in row.evidence
                assert "live execution is not authorized" in row.evidence
                assert row.execution_enabled is False
                assert "PASS" not in row.state
                statuses = session.scalars(select(Strategy.status)).all()
                assert statuses == ["RESEARCH"] * 12
                assert session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_renewals")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
