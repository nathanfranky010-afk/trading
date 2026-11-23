"""The paper page reads stored rows. An empty table says there is no paper account."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.config.loader import environment_value, project_root
from app.paper.account import open_account

WHEN = datetime(2026, 11, 22, 18, 0, tzinfo=timezone.utc)
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_paper_page_is_read_only() -> None:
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
            empty = client.get("/btps")
            assert empty.status_code == 200
            assert "No paper account." in empty.text
            assert "no_accounts" in empty.text
            assert "Not a blockchain transaction" in empty.text
            account = open_account(session, "probe", 100 * TAO, WHEN)
            page = client.get("/btps", params={"account": account.account_id})
            assert page.status_code == 200
            assert "probe" in page.text
            assert "No open position." in page.text
            assert "No stored equity curve." in page.text
            assert "withheld" in page.text
            assert client.get("/btps", params={"account": 999999999}).status_code == 404
            assert client.get("/btps", params={"account": "x"}).status_code == 400
            assert client.post("/btps").status_code == 405
            home = client.get("/")
            assert 'href="/btps"' in home.text
            transaction.rollback()
    finally:
        engine.dispose()
