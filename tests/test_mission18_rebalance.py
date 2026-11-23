"""Rebalance stays unavailable. No trade is created. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.portfolio_intelligence import REBALANCE_VERSION, record_rebalance
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import RebalanceDecision
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 23, 13, 3, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_rebalance_creates_no_trade() -> None:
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
                    record_rebalance(session, "  ", WHEN)
                row = record_rebalance(session, "research-operator", WHEN)
                again = record_rebalance(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == REBALANCE_VERSION
                assert row.state == "unavailable"
                assert row.prior_weights == 0 and row.paper_accounts == 0 and row.trade_count == 0
                assert row.turnover is None
                assert "no trade was created" in row.evidence and "turnover empty" in row.evidence
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
                assert session.scalar(select(func.count()).select_from(RebalanceDecision)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_rebalances")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
