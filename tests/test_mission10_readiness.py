"""The readiness page reports stored checks. READY is not copied from the audit."""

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
from app.api.readiness import evaluate
from app.config.loader import environment_value, project_root
from app.monitoring.freshness import inspect_freshness
from app.monitoring.incidents import collect
from app.monitoring.status import evaluate as operational_status

_SYSTEMS = ("BTIS", "BTAS", "BTSS", "BTBS", "BTRS", "BTPS", "BTES")


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_readiness_uses_stored_rows_and_refuses_post() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with Session(engine) as session:
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            page = client.get("/readiness")
            home = client.get("/")
            checks = evaluate(session)
            ready_systems = [
                name
                for name in _SYSTEMS
                if any(check.system == name for check in checks) and all(check.ready for check in checks if check.system == name)
            ]
            assert page.status_code == 200
            assert "PARTIALLY_READY" not in page.text
            assert "Not a blockchain transaction" in page.text
            assert "No stored integration-test result." in page.text
            for check in checks:
                assert check.detail in page.text
            assert page.text.count(">READY<") == sum(check.ready for check in checks) + len(ready_systems)
            now = datetime.now(timezone.utc)
            operations = operational_status(session, now)
            freshness = inspect_freshness(session, now)
            assert page.text.count(">HEALTHY<") == sum(row.status == "HEALTHY" for row in operations) + sum(row.status == "HEALTHY" for row in freshness)
            for reading in operations:
                assert f">{reading.status}<" in page.text
            assert "checkpoint_stalled" in page.text
            assert "Collection was not restarted." in page.text
            assert collect(session, now)
            assert client.post("/readiness").status_code == 405
            assert 'href="/readiness"' in home.text
            if not ready_systems:
                assert "No system is READY." in home.text
    finally:
        engine.dispose()
