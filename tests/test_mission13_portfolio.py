"""The current book is all cash. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.candidates import record
from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import bind
from app.backtesting.portfolio import BASIS_POINTS, construct, shares
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import PortfolioWeight
from app.database.models.btps import PaperAccount
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 21, 51, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def test_rotation_shares_leave_the_remainder_in_cash() -> None:
    weights = shares(("b", "a"))
    assert weights == (("a", 3333), ("b", 3333), ("cash", 3334))
    assert sum(points for _, points in weights) == BASIS_POINTS
    assert shares(()) == (("cash", BASIS_POINTS),)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_rejected_candidates_store_an_all_cash_book() -> None:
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
                with pytest.raises(ConfigError, match="capital"):
                    construct(session, dataset, 0, "research-operator", WHEN)
                version = construct(session, dataset, CAPITAL, "research-operator", WHEN)
                again = construct(session, dataset, CAPITAL, "research-operator", WHEN)
                assert again.id == version.id
                assert version.execution_enabled is False
                assert version.checkpoint_block == CHECKPOINT
                assert version.cash_rao == CAPITAL
                assert version.correlation_rows == 0
                assert version.covariance_status == "unavailable"
                assert version.covariance_reason == "no correlation row is stored through the checkpoint"
                assert version.liquidity_status == "not_applied"
                assert version.selected_names == []
                weights = list(session.scalars(select(PortfolioWeight).where(PortfolioWeight.portfolio_id == version.id)))
                assert [(row.name, row.kind, row.basis_points, row.amount_rao) for row in weights] == [
                    ("cash", "cash", BASIS_POINTS, CAPITAL)
                ]
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_versions")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_weights")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
