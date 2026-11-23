"""The simulations page shows stored research rows and leaves an empty section empty."""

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
from app.backtesting.research_orchestration import (
    record_budget,
    record_campaign,
    record_candidate,
    record_champion,
    record_experiment,
    record_hypotheses,
    record_priority,
    record_promotion,
    record_recovery,
    record_reproduction,
    record_statistics,
    record_workflow,
)
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 14, 16, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _section(page: str) -> str:
    start = page.index("<h2>Research orchestration</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_research_and_writes_nothing() -> None:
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
                assert "No stored research campaign." in before.text
                assert ">PASS<" not in _section(before.text)
                record_campaign(session, "research-operator", WHEN)
                record_hypotheses(session, "research-operator", WHEN)
                record_workflow(session, "research-operator", WHEN)
                record_budget(session, "research-operator", WHEN)
                record_experiment(session, "research-operator", WHEN)
                record_statistics(session, "research-operator", WHEN)
                record_priority(session, "research-operator", WHEN)
                record_candidate(session, "research-operator", WHEN)
                record_champion(session, "research-operator", WHEN)
                record_reproduction(session, "research-operator", WHEN)
                record_promotion(session, "research-operator", WHEN)
                record_recovery(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                section = _section(stored.text)
                assert stored.status_code == 200
                for word in (
                    ">not_authorized<",
                    ">not_registered<",
                    ">not_scheduled<",
                    ">not_budgeted<",
                    ">not_run<",
                    ">not_evaluated<",
                    ">not_prioritized<",
                    ">ineligible<",
                    ">not_compared<",
                    ">not_reproduced<",
                    ">refused<",
                    ">NOT_EVALUATED<",
                ):
                    assert word in section
                assert ">PASS<" not in section
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_campaigns")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
