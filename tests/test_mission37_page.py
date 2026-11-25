"""The simulations page shows stored operational-reliability rows and leaves an empty section empty."""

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
from app.backtesting.service_reliability import record_reliability_certificate
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 20, 41, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _section(page: str) -> str:
    start = page.index("<h2>Operational reliability</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_operational_reliability_and_writes_nothing() -> None:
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
                assert "No stored operational reliability." in before.text
                assert "No stored integration." in before.text
                record_reliability_certificate(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                section = _section(stored.text)
                assert stored.status_code == 200
                for word in (
                    ">uncontracted<",
                    ">FAIL<",
                    ">NOT_EVALUATED<",
                    ">INSUFFICIENT_DATA<",
                    ">not_run<",
                    ">unknown<",
                    ">not_authorized<",
                ):
                    assert word in section
                for word in (">CERTIFIED<", ">HEALTHY<", ">SEV-1<", "m37-assurance"):
                    assert word not in section
                assert "No stored integration." in stored.text
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.reliability_contracts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.reliability_certifications")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.operational_incidents")).scalar_one() == 0
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0337_runtime_decoder_status"
    finally:
        engine.dispose()
