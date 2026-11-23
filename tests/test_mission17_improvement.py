"""The research record stays blocked. The holdout is not searched. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.improvement import RULE_VERSION, record_improvement
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import ResearchApproval, ResearchDataset

WHEN = datetime(2026, 11, 23, 12, 30, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_research_record_stays_blocked() -> None:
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
                    record_improvement(session, "  ", WHEN)
                row = record_improvement(session, "research-operator", WHEN)
                again = record_improvement(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.status == "blocked"
                assert row.accepted_datasets == 0 and row.test_pnl_rows == 0 and row.test_pnl_rao is None
                assert row.fee_rates == 0 and row.approving_decisions == 0
                assert row.cross_subnet is False and row.holdout_searched is False
                assert "holdout not searched" in row.evidence and "cross_subnet false" in row.evidence
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(ResearchDataset)) == 0
                assert session.scalar(select(func.count()).select_from(ResearchApproval)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_improvements")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
