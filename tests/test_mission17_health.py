"""An empty journal stays insufficient. Run 82 is not copied. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.strategy_health import RULE_VERSION, record_health
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import BacktestRun

WHEN = datetime(2026, 11, 23, 12, 29, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_empty_journal_stays_insufficient() -> None:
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
                    record_health(session, "  ", WHEN)
                row = record_health(session, "research-operator", WHEN)
                again = record_health(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.status == "INSUFFICIENT_DATA"
                assert row.closed_trades == 0 and row.min_closed_trades == 2 and row.journal_entries == 0
                assert row.net_pnl_tao_rao is None and row.max_drawdown_tao_rao is None
                assert row.volatility is None and row.sharpe is None and row.sortino is None
                assert row.fees_tao_rao is None and row.turnover is None
                assert row.copied_run_id is None and row.cusum is None
                assert "run 82 is not drift" in row.evidence and "CUSUM unavailable" in row.evidence
                assert int(session.get(BacktestRun, 82).net_pnl_rao) == -19_248_739
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.strategy_health")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
