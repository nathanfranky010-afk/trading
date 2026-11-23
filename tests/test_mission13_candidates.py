"""Rejected candidates open no paper account. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.candidates import RULE_VERSION, record
from app.backtesting.comparison import persist_comparison
from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import bind
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import BacktestRun, ResearchApproval
from app.database.models.btps import PaperAccount
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 21, 48, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_current_hypotheses_are_rejected_without_a_return_rank() -> None:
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
                bound = {row.name: row for row in bind(session, dataset, WHEN)}
                persist_comparison(
                    session,
                    dataset,
                    (bound["hold_tao"], bound["buy_and_hold"], bound["momentum"]),
                    initial_capital_rao=CAPITAL,
                    observed_at=WHEN,
                )
                with pytest.raises(ConfigError, match="operator"):
                    record(session, dataset, "  ", WHEN)
                rows = {row.hypothesis_name: row for row in record(session, dataset, "research-operator", WHEN)}
                again = {row.hypothesis_name: row for row in record(session, dataset, "research-operator", WHEN)}
                assert set(again) == set(rows)
                assert all(again[name].id == rows[name].id for name in rows)
                assert set(rows) == {"hold_tao", "buy_and_hold", "momentum", "mean_reversion"}
                assert all(row.decision == "rejected" for row in rows.values())
                assert all(row.rule_version == RULE_VERSION for row in rows.values())
                assert all(row.dataset_checksum == dataset.checksum for row in rows.values())
                assert all(row.ranked_by_return is False and row.execution_enabled is False for row in rows.values())
                momentum = rows["momentum"]
                results = {item["name"]: item for item in momentum.checks}
                assert results["historical_data"]["passed"] is True
                assert results["mathematical_correctness"]["passed"] is True
                assert results["reproducibility"]["passed"] is True
                assert results["out_of_sample"]["passed"] is False
                assert results["transaction_cost"]["evidence"] == "fee rate was not stored"
                assert results["btrs"]["passed"] is False
                assert results["parameter_stability"]["passed"] is False
                assert results["cross_subnet"]["passed"] is False
                assert "19248739" not in momentum.reason
                blocked = rows["mean_reversion"]
                assert blocked.approval_id is None
                assert blocked.reason == "regimes_absent"
                assert blocked.checks == [
                    {"name": "feature_availability", "passed": False, "evidence": "regimes_absent"}
                ]
                assert session.scalar(select(func.count()).select_from(ResearchApproval)) == 3
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
                stored_loss = session.scalar(select(BacktestRun.net_pnl_rao).where(BacktestRun.id == 82))
                assert stored_loss == -19_248_739
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.strategy_candidates")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_approvals")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
