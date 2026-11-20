"""Read API exit checks. The database case rolls back."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.api.service import bind_address, create_app
from app.config.loader import load_config, project_root
from app.database.models import CollectionCheckpoint, MarketCandle, Subnet, SubnetLifecycle

WHEN = datetime(2026, 11, 19, 14, 37, tzinfo=timezone.utc)
SPOT = Decimal(5_941_902)
EXECUTED = Decimal(61_372_441)


def test_service_binds_to_localhost() -> None:
    settings = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=project_root() / "missing.env",
    )
    host, port = bind_address(settings)
    assert host == "127.0.0.1"
    assert port == 8080
    reader = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_DATABASE_URL_READER": "postgresql+psycopg://btis_reader@127.0.0.1:5432/btis_test"},
        env_file=project_root() / "missing.env",
    )
    app = create_app(reader, auth=None)
    assert app.state.engine.url.username == "btis_reader"
    app.state.engine.dispose()


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_pagination_unknown_sort_not_found_and_execution_candles() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    hide_committed(connection)
    session = Session(bind=connection)
    app = create_app(auth=None)
    app.state.session_factory = lambda: session
    app.state.close_sessions = False
    try:
        session.add(CollectionCheckpoint(stream="analytics_trades", last_block=9_000_700))
        first = SubnetLifecycle(
            netuid=64,
            registered_at_block=1,
            mechanism=1,
            market_kind="alpha_amm",
            first_seen_block=9_000_700,
        )
        second = SubnetLifecycle(
            netuid=83,
            registered_at_block=2,
            mechanism=1,
            market_kind="alpha_amm",
            first_seen_block=9_000_699,
        )
        session.add(first)
        session.add(second)
        session.flush()
        session.add(
            Subnet(
                netuid=64,
                lifecycle_id=first.id,
                market_kind="alpha_amm",
                spot_price_rao=SPOT,
                as_of_block=9_000_700,
            )
        )
        session.add(
            Subnet(
                netuid=83,
                lifecycle_id=second.id,
                market_kind="alpha_amm",
                spot_price_rao=SPOT,
                as_of_block=9_000_699,
            )
        )
        for basis, close in (("spot_state", SPOT), ("executed_trade", EXECUTED)):
            session.add(
                MarketCandle(
                    candle_basis=basis,
                    interval="1m",
                    bucket_start=WHEN,
                    lifecycle_id=first.id,
                    open_price_rao=close,
                    high_price_rao=close,
                    low_price_rao=close,
                    close_price_rao=close,
                )
            )
        session.flush()
        client = TestClient(app)
        unknown = client.get("/subnets", params={"sort": "name"})
        assert unknown.status_code == 400
        assert unknown.json()["error"]["code"] == "invalid_argument"

        page = client.get("/subnets", params={"limit": 1, "sort": "as_of_block"})
        assert page.status_code == 200
        body = page.json()
        assert len(body["items"]) == 1
        assert body["next_cursor"] is not None
        nxt = client.get(
            "/subnets",
            params={"limit": 1, "sort": "as_of_block", "cursor": body["next_cursor"]},
        )
        assert nxt.status_code == 200
        assert nxt.json()["items"][0]["netuid"] != body["items"][0]["netuid"]

        missing = client.get("/subnets/9999")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "not_found"

        executed = client.get("/candles", params={"basis": "executed_trade", "interval": "1m"})
        assert executed.status_code == 200
        payload = executed.json()
        assert payload["basis"] == "executed_trade"
        assert len(payload["items"]) == 1
        assert payload["items"][0]["close_price_rao"] == str(int(EXECUTED))
        assert str(int(SPOT)) not in payload["items"][0].values()
        assert "spot_price_rao" not in payload["items"][0]

        anomalies = client.get("/anomalies")
        assert anomalies.json()["description"] == "Research signals. Not trading instructions."
        assert client.get("/openapi.json").status_code == 200
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()
