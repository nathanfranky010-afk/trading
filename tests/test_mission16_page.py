"""The simulations page shows stored certification rows and leaves an empty section empty."""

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
from app.backtesting.certification import certify_math, register
from app.config.loader import environment_value, project_root

WHEN = datetime(2026, 11, 23, 12, 13, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_page_shows_stored_certification_and_writes_nothing() -> None:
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
                assert "No stored certification." in before.text
                assert ">PASS<" not in before.text
                register(session, "research-operator", WHEN)
                unevaluated = client.get("/btbs")
                assert "NOT_EVALUATED" in unevaluated.text
                assert "chain_continuity" in unevaluated.text
                assert ">PASS<" not in unevaluated.text
                certify_math(session, "research-operator", WHEN)
                stored = client.get("/btbs")
                assert stored.status_code == 200
                assert ">PASS<" in stored.text
                assert "checked 6; matched 6; unevaluated 0" in stored.text
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
    finally:
        engine.dispose()
