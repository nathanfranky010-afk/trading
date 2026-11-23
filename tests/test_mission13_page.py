"""The simulations page shows a stored portfolio and leaves an empty one empty. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.backtesting.allocation import evaluate
from app.backtesting.attribution import attribute
from app.backtesting.candidates import record
from app.backtesting.dataset import Request, build
from app.backtesting.experiment import open_experiment
from app.backtesting.hypotheses import bind
from app.backtesting.portfolio import construct
from app.backtesting.rebalance import decide
from app.backtesting.risk_gate import propose
from app.config.loader import environment_value, project_root
from app.database.models import Block

WHEN = datetime(2026, 11, 22, 22, 4, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_page_shows_the_stored_portfolio_and_writes_nothing() -> None:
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
                client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
                before = client.get("/btbs")
                assert before.status_code == 200
                assert "No stored portfolio." in before.text
                assert 'method="post"' not in before.text
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bind(session, dataset, WHEN)
                record(session, dataset, "research-operator", WHEN)
                portfolio = construct(session, dataset, CAPITAL, "research-operator", WHEN)
                evaluate(session, portfolio, "research-operator", WHEN)
                propose(session, portfolio, "research-operator", WHEN)
                decide(session, portfolio, "research-operator", WHEN)
                experiment = open_experiment(session, portfolio, "research-operator", WHEN)
                attribute(session, experiment, "research-operator", WHEN)
                page = client.get("/btbs")
                assert page.status_code == 200
                assert "No stored portfolio." not in page.text
                assert "regimes_absent" in page.text
                assert "m13-cash-v1" in page.text
                assert "10000" in page.text
                assert "equal_weight" in page.text and "applied" in page.text
                assert "missing_expiry" in page.text
                assert "unchanged" in page.text
                assert "not_opened" in page.text
                assert "withheld" in page.text
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.strategy_candidates")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.paper_experiments")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
