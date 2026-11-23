"""Continuous validation stays unevaluated. Run 82 is not drift. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.paper_release import VALIDATION_VERSION, record_validation
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import BacktestRun

WHEN = datetime(2026, 11, 23, 14, 32, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_validation_is_not_evaluated() -> None:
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
                row = record_validation(session, "research-operator", WHEN)
                again = record_validation(session, "research-operator", WHEN)
                stored = session.get(BacktestRun, 82)
                assert again.id == row.id
                assert row.rule_version == VALIDATION_VERSION and row.state == "NOT_EVALUATED"
                assert row.active_releases == 0 and row.journal_entries == 0
                assert row.drift is None and row.copied_run_id is None
                assert stored is not None and int(stored.net_pnl_rao) == -19_248_739
                assert "run 82 is not a drift result" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.paper_release_validations")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_entries")).scalar_one() == 0
            assert connection.execute(text("SELECT net_pnl_rao FROM btbs.backtest_runs WHERE id = 82")).scalar_one() == -19_248_739
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
