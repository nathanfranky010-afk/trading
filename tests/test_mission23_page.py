"""The simulations page shows stored learning rows and leaves an empty section empty."""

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
from app.backtesting.learning import record_challenger
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 16, 47, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _section(page: str) -> str:
    start = page.index("<h2>Learning</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_learning_and_writes_nothing() -> None:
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
                assert "No stored learning." in before.text
                assert ">PASS<" not in _section(before.text)
                record_challenger(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                section = _section(stored.text)
                assert stored.status_code == 200
                for word in (
                    ">unreconciled<",
                    ">not_attributed<",
                    ">not_compared<",
                    ">NOT_EVALUATED<",
                    ">not_calibrated<",
                    ">not_authorized<",
                    ">sealed<",
                    ">not_recommended<",
                ):
                    assert word in section
                assert ">PASS<" not in section
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_outcomes")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_challengers")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
