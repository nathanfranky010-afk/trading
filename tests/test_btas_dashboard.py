"""Dashboard pages show covered rows, empty coverage, and the API error document."""

from __future__ import annotations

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
from app.database.models import (
    CollectionCheckpoint,
    MarketOverview,
    OpportunityScore,
    SubnetAnalysisSnapshot,
    SubnetLifecycle,
)

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def test_dashboard_states() -> None:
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
            session.connection().exec_driver_sql("DELETE FROM btis.collection_checkpoints")
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            blocked = client.get("/dashboard")
            assert blocked.status_code == 503
            assert "not_ready" in blocked.text
            assert "method=\"post\"" not in blocked.text
            session.add(CollectionCheckpoint(stream="analytics_scores", last_block=10))
            session.flush()
            gap = client.get("/dashboard")
            assert gap.status_code == 200
            assert "coverage_gap" in gap.text
            assert "No rows for covered dataset analytics_scores." in gap.text
            assert "Research signals. Not trading instructions." in gap.text
            session.add(CollectionCheckpoint(stream="analytics_market_overviews", last_block=10))
            session.add(CollectionCheckpoint(stream="analytics_anomalies", last_block=10))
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
            lifecycle = SubnetLifecycle(
                netuid=209,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                SubnetAnalysisSnapshot(
                    lifecycle_id=lifecycle.id,
                    as_of_block=10,
                    netuid=209,
                    market_kind="alpha_amm",
                    tao_reserve_rao=Decimal(10),
                    model_version="btas-market-v1",
                )
            )
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=10,
                    score_version="btas-score-identity-v1",
                    score=Decimal(25),
                    excluded_reason=None,
                    rank=1,
                )
            )
            session.flush()
            covered = client.get("/dashboard", params={"window": "5m"})
            assert covered.status_code == 200
            assert covered.text.count("<button") == 1
            assert "method=\"post\"" not in covered.text
            assert "2026-11-19T00:00:00+00:00" in covered.text
            assert "Liquidity (TAO)" in covered.text
            assert '<span title="10 rao">0.00000001</span>' in covered.text
            assert "observed" in covered.text
            filtered = client.get("/dashboard", params={"min_tao_reserve": "1"})
            assert "Withheld by the reserve filter: 1." in filtered.text
            unknown = client.get("/dashboard", params={"sort": "price"})
            assert unknown.status_code == 400
            assert "invalid_argument" in unknown.text
            transaction.rollback()
    finally:
        engine.dispose()
