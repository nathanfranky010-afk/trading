"""Validation stays NOT_EVALUATED. Run 82 is not copied. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_agents import VALIDATION_VERSION, record_validation
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 0, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_validation_stays_unevaluated() -> None:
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
                    record_validation(session, "  ", WHEN)
                before = connection.execute(text("SELECT net_pnl_rao FROM btbs.backtest_runs WHERE id = 82")).scalar_one()
                row = record_validation(session, "research-operator", WHEN)
                again = record_validation(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == VALIDATION_VERSION and row.state == "NOT_EVALUATED"
                assert row.holdout_searched is False and row.cross_subnet is False and row.significance is None
                assert row.copied_run_id is None and row.copied_conclusion is False and row.accepted_datasets == 0
                assert "run 82 was not copied" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
                assert connection.execute(text("SELECT net_pnl_rao FROM btbs.backtest_runs WHERE id = 82")).scalar_one() == before
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.agent_validations")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets WHERE status = 'accepted'")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
