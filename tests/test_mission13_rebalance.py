"""An unchanged cash book stores no trade. The write rolls back."""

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
from app.backtesting.candidates import record
from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import bind
from app.backtesting.portfolio import construct
from app.backtesting.rebalance import decide, fee_identity, require_quote
from app.backtesting.risk_gate import propose
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAccount, PaperFill
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 21, 59, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def test_the_fee_identity_is_integer_division() -> None:
    assert FEE_RATE_DENOMINATOR == 65535
    assert fee_identity(FEE_RATE_DENOMINATOR, 1) == 1
    assert fee_identity(100, 0) == 0


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_an_unchanged_cash_book_stores_no_trade() -> None:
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
                with pytest.raises(ConfigError, match="proposal"):
                    decide(session, portfolio, "research-operator", WHEN)
                evaluate(session, portfolio, "research-operator", WHEN)
                propose(session, portfolio, "research-operator", WHEN)
                with pytest.raises(ConfigError, match="no_quote"):
                    require_quote(session, 0, CHECKPOINT, 1)
                row = decide(session, portfolio, "research-operator", WHEN)
                again = decide(session, portfolio, "research-operator", WHEN)
                assert again.id == row.id
                assert row.decision == "unchanged"
                assert row.drift_basis_points == 0
                assert row.turnover_names == 0
                assert row.trade_count == 0
                assert row.fee_rao is None
                assert row.price_impact is None
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(PaperFill)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.rebalance_decisions")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
