"""Cost learning stays uncalibrated. A stored zero is not learned price impact. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.learning import COST_VERSION, record_cost
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 14, 51, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_cost_learning_is_not_calibrated() -> None:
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
                    record_cost(session, "  ", WHEN)
                row = record_cost(session, "research-operator", WHEN)
                again = record_cost(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == COST_VERSION and row.state == "not_calibrated"
                assert row.quote_rows == 6 and row.null_impacts == 1 and row.zero_impacts == 5
                assert row.learned_impact is None and row.calibrated_fills == 0
                assert "a stored zero is not learned price impact" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_costs")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.liquidity_estimates")).scalar_one() == 6
            assert connection.execute(text("SELECT count(*) FROM btps.paper_fills")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
