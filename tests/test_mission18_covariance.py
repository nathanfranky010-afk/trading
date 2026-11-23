"""Covariance stays unavailable. No shrinkage estimate is stored. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.portfolio_intelligence import COVARIANCE_VERSION, record_covariance
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 12, 55, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_covariance_stays_unavailable() -> None:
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
                    record_covariance(session, "  ", WHEN)
                row = record_covariance(session, "research-operator", WHEN)
                again = record_covariance(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == COVARIANCE_VERSION
                assert row.status == "unavailable"
                assert row.correlation_rows == 0
                assert row.required_buckets == 289 and row.stored_buckets == 317
                assert row.shrinkage is None and row.condition_number is None
                assert "needs 289 closed 5m buckets" in row.evidence
                assert "317 are stored" in row.evidence
                assert "no correlation row is stored through the checkpoint" in row.evidence
                assert "shrinkage unavailable" in row.evidence
                assert row.execution_enabled is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_covariances")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
