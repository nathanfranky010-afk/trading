"""BTSS routes are GET-only. A missing checkpoint is not an empty signal list."""

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.database.models import SubnetLifecycle
from app.database.models.btss import (
    SignalFactor,
    SignalHistory,
    SignalOutcome,
    Strategy,
    StrategyCheckpoint,
    StrategyRun,
    StrategySignal,
    StrategyVersion,
)

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def test_signal_routes_are_read_only() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            for table in (
                "signal_factors",
                "signal_history",
                "signal_outcomes",
                "strategy_signals",
                "strategy_runs",
                "strategy_parameters",
                "strategy_conditions",
                "strategy_versions",
                "strategies",
                "strategy_checkpoints",
            ):
                session.connection().exec_driver_sql(f"DELETE FROM btss.{table}")
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            missing = client.get("/v1/signals")
            assert missing.status_code == 503
            assert missing.json()["error"]["code"] == "not_ready"
            page = client.get("/btss")
            assert page.status_code == 503
            assert "not_ready" in page.text
            lifecycle = session.scalars(
                select(SubnetLifecycle).where(SubnetLifecycle.market_kind == "alpha_amm", SubnetLifecycle.ended_block.is_(None)).limit(1)
            ).first()
            if lifecycle is None:
                lifecycle = SubnetLifecycle(
                    netuid=223,
                    registered_at_block=1,
                    mechanism=1,
                    market_kind="alpha_amm",
                    first_seen_block=1,
                )
                session.add(lifecycle)
                session.flush()
            session.add(Strategy(id="momentum", name="momentum", status="RESEARCH", validation_status="UNVALIDATED"))
            session.flush()
            version = StrategyVersion(
                strategy_id="momentum",
                version="0",
                code_hash="code",
                config_hash="config",
                created_at=WHEN,
            )
            session.add(version)
            session.flush()
            run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=10, status="completed")
            session.add(run)
            session.flush()
            session.add(StrategyCheckpoint(consumer="btss_registry", watermark_block=10, updated_at=WHEN))
            for signal_id, action, version_name in (("sig-a", "BUY", "v0"), ("sig-b", "SELL", "v1")):
                session.add(
                    StrategySignal(
                        signal_id=signal_id,
                        run_id=run.id,
                        version_id=version.id,
                        lifecycle_id=lifecycle.id,
                        netuid=lifecycle.netuid,
                        action=action,
                        score_is_probability=False,
                        as_of_block=10,
                        as_of=WHEN,
                        reference_price_rao=Decimal(20),
                        entry_quote_rao=Decimal(19),
                        data_quality="incomplete",
                        validation_status="UNVALIDATED",
                        execution_enabled=False,
                        input_version=version_name,
                    )
                )
            session.flush()
            session.add(SignalFactor(signal_id="sig-a", name="return", value=Decimal(1), weight=None, contribution=None, source_id="closes"))
            session.add(SignalOutcome(signal_id="sig-a", horizon="1h", outcome_version="v1", gross_scenario_return=None, net_scenario_return=None, coverage="pending", pending=True))
            session.add(SignalHistory(signal_id="sig-a", state="CREATED", reason="created", effective_at=WHEN))
            session.flush()
            denied = client.post("/btss")
            assert denied.status_code == 405
            listed = client.get("/v1/signals", params={"limit": 1})
            assert listed.status_code == 200
            body = listed.json()
            assert body["rows"][0]["signal_id"] == "sig-a"
            assert body["rows"][0]["execution_enabled"] is False
            assert body["rows"][0]["score_is_probability"] is False
            assert body["rows"][0]["as_of"].endswith("+00:00")
            assert body["rows"][0]["reference_price_rao"] == "20"
            assert body["rows"][0]["entry_quote_rao"] == "19"
            nxt = client.get("/v1/signals", params={"limit": 1, "cursor": body["next_cursor"]})
            assert nxt.json()["rows"][0]["signal_id"] == "sig-b"
            assert client.get("/v1/signals", params={"action": "short"}).status_code == 400
            assert client.get("/v1/signals/missing/factors").status_code == 404
            factors = client.get("/v1/signals/sig-a/factors")
            assert factors.json()["rows"][0]["name"] == "return"
            outcomes = client.get("/v1/signals/sig-a/outcomes")
            assert outcomes.json()["rows"][0]["pending"] is True
            assert outcomes.json()["rows"][0]["gross_scenario_return"] is None
            html = client.get("/btss", params={"limit": 1})
            assert html.status_code == 200
            assert "UNVALIDATED" in html.text
            assert "Not trading instructions" in html.text
            assert 'method="post"' not in html.text
            assert "Execute" not in html.text
            assert "2026-11-19T00:00:00+00:00" in html.text
            blank = client.get("/btss", params={"action": ""})
            assert blank.status_code == 200
            empty = client.get("/btss", params={"lifecycle_id": 999999999})
            assert "No signals for this filter." in empty.text
            assert client.get("/v1/strategies/missing/versions").status_code == 404
            transaction.rollback()
    finally:
        engine.dispose()
