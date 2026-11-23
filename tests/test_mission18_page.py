"""The simulations page shows stored portfolio intelligence and leaves an empty section empty."""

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
from app.backtesting.portfolio_intelligence import (
    record_covariance,
    record_dataset,
    record_efficiency,
    record_experiment,
    record_liquidity,
    record_optimization,
    record_rebalance,
    record_risk_budget,
    record_stress,
    record_validation,
)
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 13, 7, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _section(page: str) -> str:
    start = page.index("<h2>Portfolio intelligence</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_portfolio_intelligence_and_writes_nothing() -> None:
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
                assert "No stored portfolio intelligence." in before.text
                assert ">PASS<" not in _section(before.text)
                record_dataset(session, "research-operator", WHEN)
                record_covariance(session, "research-operator", WHEN)
                record_efficiency(session, "research-operator", WHEN)
                record_optimization(session, "research-operator", WHEN)
                record_liquidity(session, "research-operator", WHEN)
                record_risk_budget(session, "research-operator", WHEN)
                record_rebalance(session, "research-operator", WHEN)
                record_stress(session, "research-operator", WHEN)
                record_validation(session, "research-operator", WHEN)
                record_experiment(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                section = _section(stored.text)
                assert stored.status_code == 200
                for word in (
                    ">rejected<",
                    ">unavailable<",
                    ">INSUFFICIENT_DATA<",
                    ">not_applied<",
                    ">refused<",
                    ">not_observed<",
                    ">not_scored<",
                    ">not_opened<",
                ):
                    assert word in section
                assert ">PASS<" not in section
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.portfolio_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
