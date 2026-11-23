"""Predictive risk stays unevaluated. BTRS is not bypassed. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.regime_intelligence import PREDICTIVE_VERSION, record_predictive_risk
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 13, 41, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_predictive_risk_is_not_evaluated() -> None:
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
                    record_predictive_risk(session, "  ", WHEN)
                row = record_predictive_risk(session, "research-operator", WHEN)
                again = record_predictive_risk(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == PREDICTIVE_VERSION
                assert row.status == "NOT_EVALUATED"
                assert row.stored_var_rows == 0 and row.correlation_rows == 0 and row.approving_decisions == 0
                assert row.conditional_volatility is None and row.liquidity_probability is None
                assert row.correlation_stress is None and row.btrs_bypass is False
                assert "this reading does not bypass BTRS" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.regime_predictive_risk")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
