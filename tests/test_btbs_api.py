"""BTBS routes are GET-only. A stored run is labeled as a simulation."""

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.database.models.btbs import (
    BacktestDataManifest,
    BacktestEquityPoint,
    BacktestFill,
    BacktestMetric,
    BacktestOrder,
    BacktestRun,
    BacktestWarning,
)

from isolation import SIMULATIONS

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _run(config_hash: str) -> BacktestRun:
    return BacktestRun(
        status="completed",
        fidelity_label="restricted-fixture-replay",
        started_at=WHEN,
        config_hash=config_hash,
        network="finney",
        spec_version=491,
        supported_parser=True,
        execution_enabled=False,
        result_is_performance=False,
        statement="fixture replay",
    )


def test_backtest_routes_are_read_only() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            for statement in SIMULATIONS:
                connection.exec_driver_sql(statement)
            session = Session(bind=connection)
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            empty = client.get("/btbs")
            assert empty.status_code == 200
            assert "No stored runs." in empty.text
            assert "no_runs" in empty.text
            first = _run("config-a")
            second = _run("config-b")
            session.add(first)
            session.add(second)
            session.flush()
            order = BacktestOrder(
                run_id=first.id,
                signal_id="sig",
                as_of_block=10,
                as_of=WHEN,
                action="BUY",
                status="rejected",
                rejection_reason="order_size",
            )
            session.add(order)
            session.flush()
            session.add(BacktestFill(order_id=order.id, quantity_rao=None, price_rao=None, fee_rao=None, quality="not_observed"))
            session.add(BacktestMetric(run_id=first.id, name="win_rate", definition_version="v1", value=None, applicable=False))
            session.add(BacktestEquityPoint(run_id=first.id, as_of=WHEN, tao_equity_rao=Decimal(100), usd_equity=None))
            session.add(BacktestEquityPoint(run_id=first.id, as_of=datetime(2026, 11, 19, 0, 1, tzinfo=timezone.utc), tao_equity_rao=Decimal(80), usd_equity=None))
            session.add(BacktestWarning(run_id=first.id, code="missing_spot", detail="spot was not observed"))
            session.add(BacktestDataManifest(run_id=first.id, source="fixture", dataset_version="spec-491", coverage={}, start_block=10, end_block=12, checksum=None))
            session.flush()
            assert client.post("/v1/backtests").status_code == 405
            assert client.post("/btbs").status_code == 405
            listed = client.get("/v1/backtests", params={"limit": 1})
            assert listed.status_code == 200
            body = listed.json()
            assert body["simulation"] is True
            assert body["rows"][0]["id"] == second.id
            assert body["rows"][0]["execution_enabled"] is False
            assert body["rows"][0]["result_is_performance"] is False
            nxt = client.get("/v1/backtests", params={"limit": 1, "cursor": body["next_cursor"]})
            assert nxt.json()["rows"][0]["id"] == first.id
            assert client.get("/v1/backtests", params={"sort": "profit"}).status_code == 400
            assert client.get("/v1/backtests", params={"cursor": "%%%"}).status_code == 400
            assert client.get("/v1/backtests/999999999").status_code == 404
            detail = client.get(f"/v1/backtests/{first.id}")
            assert detail.json()["statement"] == "fixture replay"
            assert detail.json()["simulation"] is True
            trades = client.get(f"/v1/backtests/{first.id}/trades")
            assert trades.json()["rows"][0]["rejection_reason"] == "order_size"
            assert trades.json()["rows"][0]["fills"][0]["quantity_rao"] is None
            metrics = client.get(f"/v1/backtests/{first.id}/metrics")
            assert metrics.json()["rows"][0]["value"] is None
            assert metrics.json()["rows"][0]["applicable"] is False
            equity = client.get(f"/v1/backtests/{first.id}/equity")
            assert equity.json()["rows"][1]["tao_equity_rao"] == "80"
            assert equity.json()["rows"][1]["usd_equity"] is None
            warning = client.get(f"/v1/backtests/{first.id}/warnings")
            assert warning.json()["rows"][0]["code"] == "missing_spot"
            manifest = client.get(f"/v1/backtests/{first.id}/manifest")
            assert manifest.json()["rows"][0]["dataset_version"] == "spec-491"
            compared = client.get("/v1/backtests/compare", params={"left": first.id, "right": second.id})
            assert compared.json()["ranked"] is None
            assert [row["id"] for row in compared.json()["runs"]] == [first.id, second.id]
            assert compared.json()["controls_match"] is True
            page = client.get("/btbs")
            assert "Stored simulations" in page.text
            assert f'href="/btbs?run={first.id}"' in page.text
            assert 'method="post"' not in page.text
            selected = client.get("/btbs", params={"run": first.id})
            assert selected.status_code == 200
            assert '<b><span title="20 rao">0.00000002</span></b><span>Max drawdown (TAO)' in selected.text
            assert "missing_spot" in selected.text
            assert "order_size" in selected.text
            assert "<svg" in selected.text
            assert 'method="post"' not in selected.text
            both = client.get("/btbs", params=[("compare", first.id), ("compare", second.id)])
            assert "Performance comparison" in both.text
            assert "not ranked" in both.text
            assert client.get("/btbs", params={"run": 999999999}).status_code == 404
            assert client.get("/btbs", params={"netuid": "x"}).status_code == 400
            assert "No run matches these filters." in client.get("/btbs", params={"status": "failed"}).text
            transaction.rollback()
    finally:
        engine.dispose()
