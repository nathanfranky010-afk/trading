"""Tail risk stays unevaluated. No confidence level is chosen. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.stress_intelligence import TAIL_VERSION, record_tail
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import BacktestRun

WHEN = datetime(2026, 11, 23, 13, 16, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_tail_risk_stays_unevaluated() -> None:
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
                stored = session.get(BacktestRun, 82)
                assert stored is not None and int(stored.net_pnl_rao) == -19_248_739
                with pytest.raises(ConfigError, match="operator"):
                    record_tail(session, "  ", WHEN)
                row = record_tail(session, "research-operator", WHEN)
                again = record_tail(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == TAIL_VERSION
                assert row.status == "NOT_EVALUATED" and row.observations == 0
                assert row.var_rao is None and row.expected_shortfall_rao is None
                assert row.confidence_level is None and row.horizon is None
                assert "VaR is not a maximum loss" in row.evidence
                assert int(session.get(BacktestRun, 82).net_pnl_rao) == -19_248_739
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.tail_risk_estimates")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
