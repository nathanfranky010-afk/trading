"""A stopped analytics pass resumes, and live_blocks stays where ingestion left it."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.schedule import ANALYSIS_STREAM, INGESTION_STREAM, AnalysisInterrupted, run_pass
from app.database.models import CollectionCheckpoint, SystemHealth


def test_resume_does_not_move_ingestion_backward() -> None:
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
            session.add(CollectionCheckpoint(stream=INGESTION_STREAM, last_block=5))
            session.flush()
            with pytest.raises(AnalysisInterrupted):
                run_pass(session, stop_after=2)
            analysis = session.get(CollectionCheckpoint, ANALYSIS_STREAM)
            ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
            assert analysis is not None and analysis.last_block == 2
            assert ingestion is not None and ingestion.last_block == 5
            budget = run_pass(session)
            assert budget.blocks_processed == 3
            assert budget.elapsed_seconds >= 0
            assert budget.rss_bytes > 0
            assert analysis.last_block == 5
            assert ingestion.last_block == 5
            sample = session.scalars(select(SystemHealth).where(SystemHealth.process == "analytics")).all()[-1]
            assert sample.committed_height == 5
            assert sample.finalized_height == 5
            assert sample.lag_blocks == 0
            assert sample.rss_bytes == budget.rss_bytes
            assert sample.cpu_ratio is None
            ingestion.last_block = 4
            session.flush()
            held = run_pass(session)
            assert held.blocks_processed == 0
            assert ingestion.last_block == 4
            assert analysis.last_block == 5
            transaction.rollback()
    finally:
        engine.dispose()
