"""Safeguards stay sealed. The holdout is not searched. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.learning import SAFEGUARD_VERSION, record_safeguard
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 14, 55, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_safeguards_stay_sealed() -> None:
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
                    record_safeguard(session, "  ", WHEN)
                row = record_safeguard(session, "research-operator", WHEN)
                again = record_safeguard(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == SAFEGUARD_VERSION and row.state == "sealed"
                assert row.holdout_searched is False and row.cross_subnet is False and row.significance is None
                assert row.paper_period_reused is False
                assert row.gap_after_block == 9_544_049 and row.gap_blocks == 5_301
                assert row.accepted_datasets == 0 and row.trials == 0
                assert "not an untouched holdout" in row.evidence and "paper period absent" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_safeguards")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_optimization_trials")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
