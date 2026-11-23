"""Equal weight matches the cash book. The other methods stay unavailable. The write rolls back."""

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
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btrs import RiskPolicy
from app.database.models.btps import PaperAccount
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 21, 54, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_only_equal_weight_is_applied_and_the_holdout_is_unscored() -> None:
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
                with pytest.raises(ConfigError, match="risk-free rate"):
                    evaluate(session, portfolio, "research-operator", WHEN, risk_free_per_period=0)
                rows = {row.method: row for row in evaluate(session, portfolio, "research-operator", WHEN)}
                again = {row.method: row for row in evaluate(session, portfolio, "research-operator", WHEN)}
                assert {row.id for row in again.values()} == {row.id for row in rows.values()}
                assert set(rows) == {
                    "equal_weight",
                    "risk_budget",
                    "volatility_adjusted",
                    "mean_variance",
                    "robust_covariance",
                    "liquidity_constrained",
                }
                assert rows["equal_weight"].status == "applied"
                assert rows["equal_weight"].reason == "rotation shares match the stored weights"
                assert session.scalar(select(func.count()).select_from(RiskPolicy)) == 0
                assert rows["risk_budget"].status == "unavailable"
                assert rows["risk_budget"].reason == "r and d are unset"
                assert rows["volatility_adjusted"].reason == "btbs.risk_free_per_period is not set"
                assert rows["mean_variance"].reason == "no correlation row is stored through the checkpoint"
                assert rows["robust_covariance"].reason == rows["mean_variance"].reason
                assert rows["liquidity_constrained"].reason == "no subnet weight is stored"
                assert all(row.holdout_block == CHECKPOINT and row.holdout_scored is False for row in rows.values())
                assert all(row.execution_enabled is False for row in rows.values())
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.allocation_methods")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
