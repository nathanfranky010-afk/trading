"""Calibration stays unevaluated. No horizon is stored. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.learning import CALIBRATION_VERSION, record_calibration
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 14, 50, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_calibration_is_not_evaluated() -> None:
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
                    record_calibration(session, "  ", WHEN)
                row = record_calibration(session, "research-operator", WHEN)
                again = record_calibration(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == CALIBRATION_VERSION and row.state == "NOT_EVALUATED"
                assert row.outcome_rows == 0 and row.probability_signals == 0
                assert row.hit_rate is None and row.horizon is None
                assert row.calibration_error is None and row.discrimination is None
                assert "score is not a probability" in row.evidence and "no horizon is stored" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_calibrations")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.signal_outcomes")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategy_signals WHERE score_is_probability")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
