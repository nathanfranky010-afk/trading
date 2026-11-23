"""An empty paper journal stays insufficient. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.baseline import freeze
from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import bind
from app.backtesting.performance import evaluate
from app.backtesting.robustness import NOTE
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAccount
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 22, 15, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_an_empty_journal_is_insufficient() -> None:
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
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bind(session, dataset, WHEN)
                with pytest.raises(ConfigError, match="baseline"):
                    evaluate(session, dataset, "research-operator", WHEN)
                freeze(session, dataset, "research-operator", WHEN)
                with pytest.raises(ConfigError, match="risk-free rate"):
                    evaluate(session, dataset, "research-operator", WHEN, risk_free_per_period=0)
                rows = evaluate(session, dataset, "research-operator", WHEN)
                again = evaluate(session, dataset, "research-operator", WHEN)
                assert [row.id for row in again] == [row.id for row in rows]
                assert len(rows) == 4
                assert all(row.status == "INSUFFICIENT_DATA" for row in rows)
                assert all(row.reason == "no paper journal is stored" for row in rows)
                assert all(row.closed_trades == 0 and row.journal_entries == 0 for row in rows)
                assert all(row.net_pnl_rao is None and row.realized_pnl_rao is None for row in rows)
                assert all(row.unrealized_pnl_rao is None and row.max_drawdown_rao is None for row in rows)
                assert all(row.volatility is None and row.sharpe is None and row.sortino is None for row in rows)
                assert all(row.fees_rao is None and row.turnover is None for row in rows)
                assert all(row.note == NOTE and row.execution_enabled is False for row in rows)
                assert all(row.result_is_performance is False for row in rows)
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.monitoring_evaluations")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
