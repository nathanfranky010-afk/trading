"""The risk budget stays refused. No approving decision is written. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.portfolio_intelligence import RISK_VERSION, record_risk_budget
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btrs import RiskDecision

WHEN = datetime(2026, 11, 23, 13, 2, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_risk_budget_stays_refused() -> None:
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
                    record_risk_budget(session, "  ", WHEN)
                row = record_risk_budget(session, "research-operator", WHEN)
                again = record_risk_budget(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RISK_VERSION
                assert row.state == "refused"
                assert row.configured_policies == 0 and row.approving_decisions == 0
                assert row.risk_budget is None and row.stop_distance is None
                assert "r and d are unset" in row.evidence
                assert "no approving risk decision was written" in row.evidence
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_risk_budgets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_decisions")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
