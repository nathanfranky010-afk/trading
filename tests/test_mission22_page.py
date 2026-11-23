"""The simulations page shows stored release rows and leaves an empty section empty."""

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
from app.backtesting.paper_release import (
    record_activation,
    record_approval,
    record_canary,
    record_evidence,
    record_lifecycle,
    record_preflight,
    record_release,
    record_reliability,
    record_shadow,
    record_suspension,
    record_validation,
)
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 14, 37, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _section(page: str) -> str:
    start = page.index("<h2>Release</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_releases_and_writes_nothing() -> None:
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
                assert "No stored paper release." in before.text
                assert ">PASS<" not in _section(before.text)
                record_release(session, "research-operator", WHEN)
                record_evidence(session, "research-operator", WHEN)
                record_approval(session, "research-operator", WHEN)
                record_preflight(session, "research-operator", WHEN)
                record_shadow(session, "research-operator", WHEN)
                record_canary(session, "research-operator", WHEN)
                record_activation(session, "research-operator", WHEN)
                record_validation(session, "research-operator", WHEN)
                record_suspension(session, "research-operator", WHEN)
                record_lifecycle(session, "research-operator", WHEN)
                record_reliability(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                section = _section(stored.text)
                assert stored.status_code == 200
                for word in (
                    ">REJECTED<",
                    ">ineligible<",
                    ">refused<",
                    ">FAIL<",
                    ">not_opened<",
                    ">NOT_EVALUATED<",
                    ">not_transitioned<",
                ):
                    assert word in section
                assert ">PASS<" not in section
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.paper_releases")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
