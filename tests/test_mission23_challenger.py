"""Champion–challenger comparison stays uncompared. Run 82 is not copied. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.learning import CHALLENGER_VERSION, record_challenger
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 16, 45, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_challenger_is_not_compared() -> None:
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
                    record_challenger(session, "  ", WHEN)
                row = record_challenger(session, "research-operator", WHEN)
                again = record_challenger(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == CHALLENGER_VERSION and row.state == "not_compared"
                assert row.champion_frozen is False and row.challenger_proposed is False and row.promoted is False
                assert row.champion_rows == 0 and row.comparison_rows == 0 and row.copied_run_id is None
                assert row.virtual_capital_rao is None
                assert "no promotion was granted" in row.evidence and "run 82 is not a challenger" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_challengers")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_champions")).scalar_one() == 0
            assert connection.execute(text("SELECT net_pnl_rao FROM btbs.backtest_runs WHERE id = 82")).scalar_one() == -19248739
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
