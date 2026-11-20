"""Analysis routes use the error document. A duplicate alert inside the cooldown is not inserted."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from isolation import hide_committed
from app.analytics.alerts import record_alert
from app.api.app import create_app
from app.database.models import CollectionCheckpoint, MarketOverview, OpportunityScore, SubnetLifecycle

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def test_duplicate_inside_cooldown_is_not_inserted() -> None:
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
            first, created = record_alert(session, "score-gap", WHEN, 10, {"factor": "liquidity"}, timedelta(seconds=60))
            second, again = record_alert(session, "score-gap", WHEN + timedelta(seconds=30), 11, {"factor": "liquidity"}, timedelta(seconds=60))
            later, reopened = record_alert(session, "score-gap", WHEN + timedelta(seconds=60), 12, {"factor": "liquidity"}, timedelta(seconds=60))
            session.flush()
            assert created is True
            assert again is False
            assert second.opened_at == first.opened_at
            assert reopened is True
            assert later.as_of_block == 12
            unset, inserted = record_alert(session, "open-copy", WHEN, 10, None, None)
            copy, copied = record_alert(session, "open-copy", WHEN + timedelta(days=1), 11, None, None)
            assert inserted is True
            assert copied is False
            assert copy.opened_at == unset.opened_at
            transaction.rollback()
    finally:
        engine.dispose()


def test_routes_use_the_error_document_and_reader_rows() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, analytics=True)
            session = Session(bind=connection)
            session.connection().exec_driver_sql("DELETE FROM btis.collection_checkpoints")
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            blocked = client.get("/v1/market/overview", params={"window": "5m"})
            assert blocked.status_code == 503
            assert blocked.json()["error"]["code"] == "not_ready"
            session.add(CollectionCheckpoint(stream="analytics_flows", last_block=10))
            session.flush()
            gap = client.get("/v1/market/overview", params={"window": "5m"})
            assert gap.status_code == 409
            assert gap.json()["error"]["code"] == "coverage_gap"
            unknown = client.get("/v1/market/overview", params={"window": "5m", "sort": "price"})
            assert unknown.status_code == 400
            assert unknown.json()["error"]["code"] == "invalid_argument"
            session.add(CollectionCheckpoint(stream="analytics_market_overviews", last_block=10))
            session.add(
                MarketOverview(
                    window="5m",
                    bucket_start=WHEN,
                    as_of_block=10,
                    observed=True,
                    liquidity_tao_rao=Decimal(10),
                    model_version="btas-market-v1",
                )
            )
            session.add(CollectionCheckpoint(stream="analytics_scores", last_block=10))
            session.add(CollectionCheckpoint(stream="analytics_subnet_analysis", last_block=10))
            lifecycle = SubnetLifecycle(netuid=208, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1)
            session.add(lifecycle)
            session.flush()
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=10,
                    score_version="btas-score-identity-v1",
                    score=None,
                    excluded_reason="missing:liquidity",
                )
            )
            session.flush()
            body = client.get("/v1/market/overview", params={"window": "5m"}).json()
            assert body["rows"][0]["liquidity_tao_rao"] == "10"
            covered = client.get("/v1/flows/analysis", params={"lifecycle_id": lifecycle.id})
            assert covered.status_code == 200
            assert covered.json()["rows"] == []
            missing = client.get("/v1/subnets/9999/analysis")
            assert missing.status_code == 404
            assert missing.json()["error"]["code"] == "not_found"
            rankings = client.get("/v1/rankings/opportunities")
            assert rankings.status_code == 200
            assert rankings.json()["rows"] == []
            detail = client.get(f"/v1/rankings/opportunities/{lifecycle.id}")
            assert detail.status_code == 200
            assert detail.json()["row"]["excluded_reason"] == "missing:liquidity"
            transaction.rollback()
    finally:
        engine.dispose()
