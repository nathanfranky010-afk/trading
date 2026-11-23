"""The simulations page shows stored operational rows and leaves an empty section empty."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.backtesting.champion import record_comparison
from app.backtesting.improvement import record_improvement
from app.backtesting.maintenance import renew
from app.backtesting.operations import review
from app.backtesting.promotion_request import request_promotion
from app.backtesting.reliability import record_reliability
from app.backtesting.rollback import record_rollback
from app.backtesting.strategy_health import record_health
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 12, 38, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _operations(page: str) -> str:
    start = page.index("<h2>Operations</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_operations_and_writes_nothing() -> None:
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
                assert "No stored operations." in before.text
                assert ">PASS<" not in _operations(before.text)
                review(session, "research-operator", WHEN)
                renew(session, "research-operator", WHEN)
                record_health(session, "research-operator", WHEN)
                record_improvement(session, "research-operator", WHEN)
                record_comparison(session, "research-operator", WHEN)
                request_promotion(session, "research-operator", WHEN)
                record_rollback(session, "research-operator", WHEN)
                record_reliability(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                section = _operations(stored.text)
                assert stored.status_code == 200
                for word in (
                    ">BLOCKED<",
                    ">FAIL<",
                    ">INSUFFICIENT_DATA<",
                    ">blocked<",
                    ">not_compared<",
                    ">refused<",
                    ">unavailable<",
                    ">NOT_EVALUATED<",
                    "not measured",
                ):
                    assert word in section
                assert ">PASS<" not in section
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.operational_reviews")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
