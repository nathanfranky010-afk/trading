"""A proposed buy is rejected and posts no paper fill. The write rolls back."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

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
from app.backtesting.risk_gate import propose
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAccount, PaperEntry, PaperFill
from app.database.models.btrs import RiskPolicy
from app.database.models.btes import ExecutionOrder
from app.risk.decision import Policy, RiskRequest, evaluate as decide

WHEN = datetime(2026, 11, 22, 21, 55, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_an_unset_budget_rejects_a_buy_that_reaches_it() -> None:
    request = RiskRequest(
        signal_id="budget-probe",
        signal_block=CHECKPOINT,
        expires_at=WHEN + timedelta(minutes=5),
        evaluated_at=WHEN,
        strategy="buy_and_hold",
        strategy_version="0",
        lifecycle_id=1,
        netuid=1,
        block_number=CHECKPOINT,
        spec_version=493,
        action="BUY",
        requested_rao=10_000_000_000,
        equity_rao=CAPITAL,
        cash_rao=CAPITAL,
        held_alpha_rao=None,
        spot_rao=5_000_000,
        reserve_tao_rao=CAPITAL,
        quote_size_rao=10_000_000_000,
        quote_output_rao=1_000,
        quote_slippage_rao=0,
        spot_block=CHECKPOINT,
        peak_equity_rao=CAPITAL,
        regime="sideways",
        correlation=Decimal("0"),
        correlation_observations=30,
        returns=(Decimal("0.01"), Decimal("-0.01")),
        whale_count=0,
        execution_enabled=False,
    )
    decision = decide(Policy(), request)
    assert decision.verdict == "REJECT"
    assert decision.reason == "risk_budget_not_configured"
    assert decision.permitted_rao is None
    assert decision.execution_enabled is False


def test_the_stored_buy_is_rejected_and_posts_no_fill() -> None:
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
                with pytest.raises(ConfigError, match="allocation"):
                    propose(session, portfolio, "research-operator", WHEN)
                evaluate(session, portfolio, "research-operator", WHEN)
                row = propose(session, portfolio, "research-operator", WHEN)
                again = propose(session, portfolio, "research-operator", WHEN)
                assert again.id == row.id
                assert row.verdict == "REJECT"
                assert row.reason == "missing_expiry"
                assert row.permitted_rao is None
                assert row.execution_enabled is False
                policy = session.scalar(select(RiskPolicy))
                assert policy is not None
                assert policy.risk_budget is None and policy.stop_distance is None
                assert policy.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(PaperEntry)) == 0
                assert session.scalar(select(func.count()).select_from(PaperFill)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_proposals")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_decisions")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_policies")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
