"""An empty experiment stores no performance. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.allocation import evaluate
from app.backtesting.attribution import attribute
from app.backtesting.candidates import record
from app.backtesting.dataset import Request, build
from app.backtesting.experiment import open_experiment
from app.backtesting.hypotheses import bind
from app.backtesting.portfolio import BASIS_POINTS, construct
from app.backtesting.rebalance import decide
from app.backtesting.risk_gate import propose
from app.backtesting.robustness import NOTE
from app.config.loader import environment_value, project_root
from app.database.models import Block
from app.database.models.btps import PaperAccount
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 22, 3, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_an_empty_experiment_stores_no_performance() -> None:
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
                record(session, dataset, "research-operator", WHEN)
                portfolio = construct(session, dataset, CAPITAL, "research-operator", WHEN)
                evaluate(session, portfolio, "research-operator", WHEN)
                propose(session, portfolio, "research-operator", WHEN)
                decide(session, portfolio, "research-operator", WHEN)
                experiment = open_experiment(session, portfolio, "research-operator", WHEN)
                row = attribute(session, experiment, "research-operator", WHEN)
                again = attribute(session, experiment, "research-operator", WHEN)
                assert again.id == row.id
                assert row.closed_trades == 0
                assert row.net_pnl_rao is None
                assert row.realized_pnl_rao is None
                assert row.unrealized_pnl_rao is None
                assert row.total_return is None
                assert row.max_drawdown_rao is None
                assert row.sharpe is None
                assert row.fees_rao is None
                assert row.cash_basis_points == BASIS_POINTS
                assert row.strategy_pnl == {}
                assert row.note == NOTE
                assert row.execution_enabled is False
                assert row.result_is_performance is False
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.experiment_attributions")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
