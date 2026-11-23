"""The dry-run page reads stored rows. An empty table says there is no dry-run order."""

import os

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
from app.execution.lifecycle import Machine
from app.execution.policy import ExecutionPolicy
from app.execution.store import save
from app.execution.unsigned import ObservedCall, prepare
from tests.test_btes_policy import WHEN, _request

OBSERVED = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_dry_run_page_is_read_only() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    policy = ExecutionPolicy()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            empty = client.get("/btes")
            assert empty.status_code == 200
            assert "No dry-run order." in empty.text
            assert "no_orders" in empty.text
            assert "Not a blockchain transaction" in empty.text
            machine = Machine()
            step = machine.advance(policy, _request(), WHEN, OBSERVED)
            assert step.order is not None and step.order.intent_id is not None
            prepared = prepare(policy, _request(), OBSERVED)
            assert prepared.call is not None
            save(session, machine, WHEN, {"decision": _request()}, {step.order.intent_id: prepared.call})
            page = client.get("/btes", params={"order": "decision"})
            assert page.status_code == 200
            assert "DRY_RUN_COMPLETE" in page.text
            assert "add_stake_limit" in page.text
            assert "No stored decision." in page.text
            assert "No expiration warning." in page.text
            assert "withheld" in page.text
            assert "5ObservedHotkey" not in page.text
            assert client.get("/btes", params={"order": "missing"}).status_code == 404
            assert client.post("/btes").status_code == 405
            home = client.get("/")
            assert 'href="/btes"' in home.text
            transaction.rollback()
    finally:
        engine.dispose()
