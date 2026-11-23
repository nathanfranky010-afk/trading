"""A rolled-back paper fill keeps the ledger. A stored buy is refused."""

import os
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.liquidity import price_impact
from app.api.app import create_app
from app.config.loader import environment_value, project_root
from app.database.models.btps import PaperEntry, PaperFill, PaperOrder, PaperSnapshot
from app.database.models.btss import StrategySignal
from app.paper.account import open_account, snapshot
from app.paper.signal import propose
from app.risk.decision import Policy
from app.risk.paper import PaperBook, paper
from tests.test_mission10_e2e import OUTPUT, SIZE, TAO, _fixture, _market

SPOT = 5_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_paper_fill_reconciles_and_a_stored_buy_is_refused() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    policy = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
                stored = session.scalars(
                    select(StrategySignal).where(StrategySignal.action == "BUY", StrategySignal.validation_status == "UNVALIDATED").limit(1)
                ).first()
                assert stored is not None and stored.expires_at is None
                refused = paper(session, policy, stored.signal_id, PaperBook(stored.as_of, None, None, None, None, None, None))
                assert refused.reason == "missing_expiry" and refused.execution_enabled is False
                account = open_account(session, "m11-paper", 100 * TAO, stored.as_of)
                blocked = propose(session, policy, account.account_id, stored.signal_id, stored.as_of, SIZE, None)
                assert blocked.reason == "unvalidated" and blocked.decision is None
                lifecycle, block_number = _market(session)
                _fixture(session, lifecycle, block_number, stored.as_of)
                approved = propose(session, policy, account.account_id, "m10-valid", stored.as_of, SIZE, (Decimal("0.01"), Decimal("-0.01")))
                assert approved.decision is not None and approved.decision.verdict == "APPROVE"
                assert approved.decision.execution_enabled is False
                view = snapshot(session, account.account_id, {lifecycle.id: SPOT})
                mark = (OUTPUT * SPOT) // TAO
                assert view.tao_rao == 100 * TAO - SIZE
                assert view.alpha_rao[lifecycle.id] == OUTPUT
                assert view.realized_tao_rao == 0
                assert view.equity_tao_rao == view.tao_rao + mark
                assert view.equity_tao_rao - view.tao_rao - SIZE == mark - SIZE
                assert price_impact(0, SIZE) == 0
                fill = session.scalars(select(PaperFill).join(PaperOrder).where(PaperOrder.signal_id == "m10-valid")).one()
                assert int(fill.size_rao) == SIZE and int(fill.output_rao) == OUTPUT and fill.fee_rao is None
                assert fill.execution_enabled is False
                order = session.scalars(select(PaperOrder).where(PaperOrder.signal_id == "m10-valid")).one()
                assert order.status == "filled" and order.policy_version == approved.decision.policy_version
                stored_snap = session.scalars(select(PaperSnapshot).where(PaperSnapshot.order_id == order.id)).one()
                assert int(stored_snap.equity_tao_rao) == view.equity_tao_rao
                assert int(stored_snap.realized_tao_rao) == 0
                again = propose(session, policy, account.account_id, "m10-valid", stored.as_of, SIZE, (Decimal("0.01"), Decimal("-0.01")))
                assert again.decision is not None and again.decision.decision_id == approved.decision.decision_id
                assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.kind == "buy")) == 1
                assert session.scalar(select(func.count()).select_from(PaperFill)) == 1
                replayed = snapshot(session, account.account_id, {lifecycle.id: SPOT})
                assert replayed.tao_rao == view.tao_rao and replayed.equity_tao_rao == view.equity_tao_rao
                page = client.get("/btps", params={"account": account.account_id})
                assert "Not a blockchain transaction" in page.text
                assert stored.validation_status == "UNVALIDATED"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_fills")).scalar_one() == 0
    finally:
        engine.dispose()
