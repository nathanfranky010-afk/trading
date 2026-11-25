"""Live collection chart. The series helper does not touch the database."""

from __future__ import annotations

import os
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.pipeline import INGESTION
from app.api.app import create_app
from app.api.live_view import observed_series, spot_order
from app.database.models import CollectionCheckpoint


def test_largest_spot_change_leads_and_a_tie_keeps_the_lower_netuid() -> None:
    ordered = spot_order(
        [
            (1, 7, Decimal(0)),
            (2, 35, Decimal("0.02")),
            (3, 113, Decimal("0.07")),
            (4, 26, Decimal("0.02")),
        ]
    )
    assert ordered == [3, 4, 2, 1]


def test_gap_breaks_the_line_and_a_missing_value_stays_missing() -> None:
    points = observed_series([10, 11, 13], {10: 4, 11: 0, 13: None})
    assert points == [Decimal(4), Decimal(0), None, None]


def test_home_draws_the_stored_live_blocks() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        session = Session(bind=connection)
        checkpoint = session.get(CollectionCheckpoint, INGESTION)
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/")
        assert page.status_code == 200
        assert "Live collection" in page.text
        if checkpoint is None or checkpoint.last_block is None:
            assert "Data not yet collected" in page.text
            return
        assert f"{checkpoint.last_block:,}" in page.text
        assert '<svg class="chart"' in page.text
        assert "Events stored" in page.text
        assert "http-equiv=\"refresh\"" in page.text
        stored = session.scalars(select(CollectionCheckpoint).where(CollectionCheckpoint.stream == INGESTION)).first()
        assert stored is not None
        assert stored.last_block == checkpoint.last_block
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()
