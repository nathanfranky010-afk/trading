"""Readiness uses the configured windows and does not write live_blocks."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, load_config, project_root
from app.config.settings import DURATION_SECONDS
from app.database.models import Block, CollectionCheckpoint
from app.paper.readiness import REPLAY, advance_replay, historical_ready, survey

WHEN = datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc)
START = 9_620_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_24h_lookback_plus_its_base_bucket_stays_289() -> None:
    settings = load_config(require_database=False)
    regime = settings.btas.regime
    scoring = settings.btas.scoring
    assert regime is not None and scoring is not None
    assert regime.lookback_buckets + 1 == 289
    assert scoring.lookback_buckets + 1 == 289
    depth = regime.lookback_buckets * (regime.vol_baseline_windows + 1) + 1
    assert depth > 289
    correlation = settings.btas.correlation
    assert correlation is not None
    longest = DURATION_SECONDS["30d"] // DURATION_SECONDS["1h"] + 1
    assert longest != depth


def test_a_short_fixture_does_not_invent_a_live_or_replay_checkpoint() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            for offset in range(3):
                session.add(
                    Block(
                        block_number=START + offset,
                        block_hash=f"paper-ready-window-{offset}",
                        block_time=WHEN + timedelta(seconds=12 * offset),
                        spec_version=491,
                        source="backfill",
                    )
                )
            session.flush()
            assert historical_ready(session, START, START + 2, min_blocks=3) == (True, "ready")
            assert session.get(CollectionCheckpoint, "live_blocks") is None
            moved, reason = advance_replay(session, START + 2, WHEN)
            assert moved is False and reason == "short_history"
            assert session.get(CollectionCheckpoint, REPLAY) is None
            report = survey(session)
            assert report.ingestion_block is None and report.replay_block is None
            named = {feature.name: feature for feature in report.features}
            assert named["indicators"].reason == "not_configured"
            assert named["regime"].reason == "short_history"
            assert named["scoring"].required == named["regime"].required
            assert named["correlation 30d"].required != named["regime"].required
            session.add(
                CollectionCheckpoint(stream=REPLAY, last_block=START, last_hash="paper-ready-window-0", spec_version=491, updated_at=WHEN)
            )
            session.add(
                Block(
                    block_number=START + 3,
                    block_hash="paper-ready-window-496",
                    block_time=WHEN + timedelta(seconds=36),
                    spec_version=496,
                    source="backfill",
                )
            )
            session.flush()
            refused, why = advance_replay(session, START + 3, WHEN)
            assert refused is False and why == "unsupported_runtime"
            assert session.get(CollectionCheckpoint, REPLAY).last_block == START
            missing, hole = advance_replay(session, START + 5, WHEN)
            assert missing is False and hole == "gap"
            assert session.get(CollectionCheckpoint, REPLAY).last_block == START
            again = survey(session)
            assert again.replay_block == START and again.ingestion_block is None
            transaction.rollback()
        with engine.connect() as connection:
            session = Session(bind=connection)
            assert session.scalar(select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream == REPLAY)) is None
            assert session.get(CollectionCheckpoint, "live_blocks") is None
    finally:
        engine.dispose()
