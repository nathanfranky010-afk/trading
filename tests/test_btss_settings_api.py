"""Strategy settings routes. Writes stay inside the test transaction."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.auth.service import Authenticator
from app.config.settings import AuthSettings
from app.database.models import CollectionJob, SubnetLifecycle
from app.database.models.btss import Strategy, StrategyRun, StrategySignal, StrategyVersion
from app.strategy.momentum import MomentumStrategy

WHEN = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)
HYPOTHESIS = "Fast EMA above the slow EMA, with positive flow, may continue."


def test_settings_routes_save_version_zero_and_refuse_execution() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        cursor = session.scalar(select(CollectionJob.cursor).where(CollectionJob.id == 1))
        signed_out = TestClient(
            create_app(lambda: session, auth=Authenticator("s" * 40, AuthSettings()), close_sessions=False)
        )
        denied = signed_out.get("/v1/strategy-settings", follow_redirects=False)
        assert denied.status_code == 401
        assert denied.json()["error"]["code"] == "unauthenticated"
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        assert client.post("/btss").status_code == 405
        missing = client.get("/v1/strategy-settings/not-a-strategy")
        assert missing.status_code == 404
        schema = client.get("/v1/strategy-settings/momentum")
        assert schema.status_code == 200
        body = schema.json()
        assert body["version"] == "0"
        assert body["validation_status"] == "UNVALIDATED"
        assert body["execution_enabled"] is False
        assert body["stored"] is None
        fast = next(field for field in body["fields"] if field["key"] == "ema_fast")
        assert fast["default"] == 12
        before = session.scalar(select(func.count()).select_from(StrategyVersion))
        invalid = client.post("/v1/strategy-settings/momentum/validate", json={"parameters": {"ema_fast": True}})
        assert invalid.status_code == 400
        checked = client.post("/v1/strategy-settings/momentum/validate", json={"parameters": {}})
        assert checked.status_code == 200
        assert checked.json()["canonical"] == MomentumStrategy().validate_config({})
        assert checked.json()["execution_enabled"] is False
        assert session.scalar(select(func.count()).select_from(StrategyVersion)) == before
        rejected = client.post(
            "/v1/strategy-settings/momentum",
            json={"parameters": {}, "hypothesis": HYPOTHESIS, "origin": "HUMAN", "validation_status": "VALIDATED"},
        )
        assert rejected.status_code == 400
        window = client.post(
            "/v1/strategy-settings/capital_flow",
            json={"parameters": {"windows": ["5m"]}, "hypothesis": HYPOTHESIS, "origin": "HUMAN"},
        )
        assert window.status_code == 400
        saved = client.post(
            "/v1/strategy-settings/momentum",
            json={"parameters": {}, "hypothesis": HYPOTHESIS, "origin": "HUMAN"},
        )
        assert saved.status_code == 200
        document = saved.json()
        assert document["validation_status"] == "UNVALIDATED"
        assert document["execution_enabled"] is False
        assert document["selected"] is False
        version_id = document["version_id"]
        repeated = client.post(
            "/v1/strategy-settings/momentum",
            json={"parameters": {}, "hypothesis": HYPOTHESIS, "origin": "HUMAN"},
        )
        assert repeated.json()["version_id"] == version_id
        changed = client.post(
            "/v1/strategy-settings/momentum",
            json={"parameters": {"ema_fast": 10}, "hypothesis": HYPOTHESIS, "origin": "HUMAN"},
        )
        assert changed.status_code == 200
        assert changed.json()["version_id"] == version_id
        compared = client.post("/v1/strategy-settings/momentum/compare", json={"parameters": {}})
        assert compared.status_code == 200
        assert compared.json()["same"] is False
        selected = client.post("/v1/strategy-settings/momentum/select")
        assert selected.status_code == 200
        assert selected.json()["selected"] is True
        assert selected.json()["validation_status"] == "UNVALIDATED"
        assert selected.json()["execution_enabled"] is False
        strategy = session.get(Strategy, "momentum")
        assert strategy is not None
        assert strategy.validation_status == "UNVALIDATED"
        readiness = client.post("/v1/strategy-settings/momentum/evaluate")
        assert readiness.status_code == 200
        report = readiness.json()
        assert report["ready"] is False
        assert report["execution_enabled"] is False
        assert "worker_uses_selected_configuration" in report["reasons"]
        assert "no_saved_configuration" not in report["reasons"]
        lifecycle_id = session.scalar(select(func.min(SubnetLifecycle.id)))
        assert lifecycle_id is not None
        run = StrategyRun(version_id=version_id, evaluated_at=WHEN, watermark_block=1, status="completed")
        session.add(run)
        session.flush()
        session.add(
            StrategySignal(
                signal_id="settings-lock",
                run_id=run.id,
                version_id=version_id,
                lifecycle_id=lifecycle_id,
                netuid=1,
                action="HOLD",
                signal_score=None,
                score_is_probability=False,
                as_of_block=1,
                as_of=WHEN,
                data_quality="incomplete",
                validation_status="UNVALIDATED",
                execution_enabled=False,
                reasons=["settings-lock"],
                input_version="btss-settings-test",
            )
        )
        session.flush()
        locked = client.post(
            "/v1/strategy-settings/momentum",
            json={"parameters": {"ema_fast": 8}, "hypothesis": HYPOTHESIS, "origin": "HUMAN"},
        )
        assert locked.status_code == 409
        assert locked.json()["error"]["code"] == "signals_stored"
        current = client.get("/v1/strategy-settings/momentum").json()
        assert current["stored"]["parameters"]["ema_fast"] == 10
        assert session.scalar(select(CollectionJob.cursor).where(CollectionJob.id == 1)) == cursor
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()
