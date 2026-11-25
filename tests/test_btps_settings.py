"""The paper page saves a virtual account from the form and leaves live execution off."""

import os

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.config.loader import environment_value, project_root

NAME = "ui-paper-settings"


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _remove(engine) -> None:
    with engine.begin() as connection:
        account_id = connection.execute(
            text("SELECT id FROM btps.paper_accounts WHERE name = :name"),
            {"name": NAME},
        ).scalar()
        if account_id is None:
            return
        for statement in (
            "DELETE FROM btps.paper_legs WHERE account_id = :account_id",
            "DELETE FROM btps.paper_entries WHERE account_id = :account_id",
            "DELETE FROM btps.paper_workers WHERE account_id = :account_id",
            "DELETE FROM btps.paper_alerts WHERE account_id = :account_id",
            "DELETE FROM btps.paper_accounts WHERE id = :account_id",
        ):
            connection.execute(text(statement), {"account_id": account_id})


def test_the_settings_form_explains_each_field_and_saves_only_what_was_typed() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        _remove(engine)
        client = TestClient(create_app(sessionmaker(bind=engine), auth=None))
        page = client.get("/btps")
        assert page.status_code == 200
        assert "No paper account." in page.text
        assert 'action="/paper/settings"' in page.text
        assert "Leave this and stop distance blank" in page.text
        assert "more than 9 decimal places" in page.text
        assert "Select a quote size" in page.text
        assert "Require volatility" in page.text
        assert "no approved number" in page.text
        assert "Stays false" in page.text
        assert 'name="execution_enabled"' not in page.text
        assert client.post("/btps").status_code == 405
        wallet = client.post(
            "/paper/settings",
            data={
                "name": "5" + ("A" * 47),
                "opening_tao": "100",
                "order_size_tao": "10",
                "mode": "HISTORICAL_REPLAY",
                "run_id": "ui-paper-run",
            },
        )
        assert wallet.status_code == 400
        assert "wallet" in wallet.text
        refused = client.post(
            "/paper/settings",
            data={
                "name": NAME,
                "opening_tao": "100",
                "order_size_tao": "10",
                "risk_budget": "0.01",
                "mode": "HISTORICAL_REPLAY",
                "run_id": "ui-paper-run",
            },
        )
        assert refused.status_code == 400
        assert "set together" in refused.text
        saved = client.post(
            "/paper/settings",
            data={
                "name": NAME,
                "opening_tao": "100",
                "order_size_tao": "10",
                "mode": "HISTORICAL_REPLAY",
                "run_id": "ui-paper-run",
                "execution_enabled": "true",
            },
            follow_redirects=False,
        )
        assert saved.status_code == 303
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT a.initial_tao_rao, a.execution_enabled, a.mode, a.run_id, w.status, w.requested_rao, "
                    "w.risk_budget, w.execution_enabled, w.require_volatility, w.max_spot_age_blocks, w.max_drawdown_rao "
                    "FROM btps.paper_accounts a JOIN btps.paper_workers w ON w.account_id = a.id WHERE a.name = :name"
                ),
                {"name": NAME},
            ).one()
        assert int(row[0]) == 100_000_000_000
        assert row[1] is False and row[7] is False
        assert row[2] == "HISTORICAL_REPLAY" and row[3] == "ui-paper-run"
        assert row[4] == "paused"
        assert int(row[5]) == 10_000_000_000
        assert row[6] is None
        assert row[8] is True and int(row[9]) == 5 and row[10] is None
        shown = client.get(saved.headers["location"])
        assert shown.status_code == 200
        assert NAME in shown.text
        assert "paused" in shown.text
        armed = client.post(
            "/paper/settings",
            data={
                "name": NAME,
                "opening_tao": "100",
                "order_size_tao": "10",
                "mode": "HISTORICAL_REPLAY",
                "run_id": "ui-paper-run",
                "arm": "on",
                "policy_form": "1",
                "max_spot_age_blocks": "5",
                "enforce_reserve": "on",
            },
            follow_redirects=False,
        )
        assert armed.status_code == 303
        with engine.connect() as connection:
            status, volatility = connection.execute(
                text(
                    "SELECT w.status, w.require_volatility FROM btps.paper_workers w "
                    "JOIN btps.paper_accounts a ON a.id = w.account_id WHERE a.name = :name"
                ),
                {"name": NAME},
            ).one()
        assert status == "running" and volatility is False
        changed = client.post(
            "/paper/settings",
            data={
                "name": NAME,
                "opening_tao": "101",
                "order_size_tao": "10",
                "mode": "HISTORICAL_REPLAY",
                "run_id": "ui-paper-run",
            },
        )
        assert changed.status_code == 400
        assert "duplicate_ref" in changed.text
    finally:
        _remove(engine)
        engine.dispose()
