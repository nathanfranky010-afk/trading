"""BTRS rows stay on btis_test and roll back. The same decision id is stored once."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.config.loader import environment_value, project_root
from app.database.models.btrs import RiskDecision
from app.risk.decision import Policy, RiskRequest
from app.risk.store import PolicyConflict, record

WHEN = datetime(2026, 11, 22, tzinfo=timezone.utc)
TAO = 1_000_000_000
EQUITY = 100 * TAO


def _request(**changes) -> RiskRequest:
    values = dict(
        signal_id="sig",
        signal_block=10,
        expires_at=WHEN + timedelta(minutes=5),
        evaluated_at=WHEN,
        strategy="buy_and_hold",
        strategy_version="0",
        lifecycle_id=2,
        netuid=1,
        block_number=10,
        spec_version=493,
        action="BUY",
        requested_rao=10 * TAO,
        equity_rao=EQUITY,
        cash_rao=15 * TAO,
        held_alpha_rao=None,
        spot_rao=5_000_000,
        reserve_tao_rao=20_000 * TAO,
        quote_size_rao=10 * TAO,
        quote_output_rao=1_000,
        quote_slippage_rao=0,
        spot_block=10,
        peak_equity_rao=EQUITY,
        regime="sideways",
        correlation=Decimal("0"),
        correlation_observations=30,
        returns=(Decimal("0.01"), Decimal("-0.01")),
        whale_count=0,
        execution_enabled=False,
    )
    values.update(changes)
    return RiskRequest(**values)


def _policy() -> Policy:
    return Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_one_id_is_stored_once_and_the_second_buy_cannot_reuse_the_cash() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            empty = client.get("/btrs")
            assert empty.status_code == 200
            assert "No stored decisions." in empty.text
            assert "no_decisions" in empty.text
            first = record(session, _policy(), _request())
            again = record(session, _policy(), _request())
            assert again.decision_id == first.decision_id
            assert again.verdict == "APPROVE"
            assert session.scalar(select(func.count()).select_from(RiskDecision)) == 1
            second = record(session, _policy(), _request(signal_id="sig-2"))
            assert second.verdict == "REJECT"
            assert second.reason == "insufficient_tao"
            assert second.decision_id != first.decision_id
            reserved = session.scalar(
                select(func.coalesce(func.sum(RiskDecision.permitted_rao), 0)).where(RiskDecision.verdict == "APPROVE")
            )
            assert int(reserved) == 10 * TAO
            with pytest.raises(PolicyConflict):
                record(session, Policy(risk_budget=Decimal("0.02"), stop_distance=Decimal("0.05")), _request(signal_id="sig-3"))
            page = client.get("/btrs")
            assert page.status_code == 200
            assert "APPROVE" in page.text
            assert "insufficient_tao" in page.text
            detail = client.get("/btrs", params={"decision": first.decision_id})
            assert detail.status_code == 200
            assert "execution_enabled" in detail.text
            assert client.get("/btrs", params={"decision": "missing"}).status_code == 404
            assert client.get("/btrs", params={"verdict": "maybe"}).status_code == 400
            assert client.post("/btrs").status_code == 405
            home = client.get("/")
            assert home.status_code == 200
            assert 'href="/btrs"' in home.text
            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.add(
                        RiskDecision(
                            decision_id="forced",
                            policy_id=session.scalar(select(RiskDecision.policy_id).limit(1)),
                            signal_id="sig",
                            lifecycle_id=2,
                            netuid=1,
                            block_number=10,
                            action="BUY",
                            verdict="APPROVE",
                            reason="approved",
                            reasons=["approved"],
                            requested_rao=1,
                            permitted_rao=1,
                            cash_rao=1,
                            evaluated_at=WHEN,
                            execution_enabled=True,
                        )
                    )
                    session.flush()
            transaction.rollback()
    finally:
        engine.dispose()
