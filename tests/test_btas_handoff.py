"""A later score does not change an export cut off at the earlier block."""

from __future__ import annotations

import csv
import os
from decimal import Decimal

import pyarrow.parquet as pq
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.handoff import STATEMENT, export_scores
from app.database.models import OpportunityScore, SubnetLifecycle


def test_future_score_leaves_the_export_unchanged(tmp_path) -> None:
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
            lifecycle = SubnetLifecycle(
                netuid=220,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=10,
                    score_version="btas-score-identity-v1",
                    score=Decimal(25),
                    rank=1,
                )
            )
            session.flush()
            first = export_scores(session, tmp_path / "first", 10)
            assert first["statement"] == STATEMENT
            assert first["coverage"]["score_rows"] == 1
            assert first["coverage"]["max_as_of_block"] == 10
            saved = list(csv.DictReader((tmp_path / "first" / "opportunity_scores.csv").open()))
            assert saved == [{"lifecycle_id": str(lifecycle.id), "as_of_block": "10", "score_version": "btas-score-identity-v1", "score": "25.000000000000000000", "excluded_reason": "", "rank": "1", "coverage": ""}]
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=11,
                    score_version="btas-score-identity-v1",
                    score=Decimal(99),
                    rank=1,
                )
            )
            session.flush()
            assert list(csv.DictReader((tmp_path / "first" / "opportunity_scores.csv").open())) == saved
            second = export_scores(session, tmp_path / "second", 10)
            assert second["files"]["opportunity_scores"]["csv_sha256"] == first["files"]["opportunity_scores"]["csv_sha256"]
            assert second["coverage"]["score_rows"] == 1
            loaded = pq.read_table(tmp_path / "second" / "opportunity_scores.parquet").to_pydict()
            assert loaded["score"] == ["25.000000000000000000"]
            assert loaded["as_of_block"] == ["10"]
            later = export_scores(session, tmp_path / "later", 11)
            assert later["coverage"]["score_rows"] == 2
            transaction.rollback()
    finally:
        engine.dispose()
