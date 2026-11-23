"""The six allocation methods stay unavailable. No solver is called. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.portfolio_intelligence import METHODS, OPTIMIZATION_VERSION, record_optimization
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 12, 58, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_six_methods_stay_unavailable() -> None:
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
                    record_optimization(session, "  ", WHEN)
                rows = record_optimization(session, "research-operator", WHEN)
                again = record_optimization(session, "research-operator", WHEN)
                assert [row.id for row in again] == [row.id for row in rows]
                assert [row.method for row in rows] == sorted(METHODS)
                assert len(rows) == 6
                assert all(row.rule_version == OPTIMIZATION_VERSION and row.status == "unavailable" for row in rows)
                assert all(row.portfolio_books == 0 and row.holdout_scored is False and row.risk_aversion is None for row in rows)
                assert all("lambda empty" in row.evidence and "no solver was called" in row.evidence for row in rows)
                assert all(row.execution_enabled is False for row in rows)
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_optimizations")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
