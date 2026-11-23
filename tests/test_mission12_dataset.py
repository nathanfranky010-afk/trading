"""A research dataset stops at the stored analytics checkpoint. The write rolls back."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.pipeline import CANDLES
from app.backtesting.dataset import DEFAULT_FEATURES, Request, build
from app.config.loader import environment_value, project_root
from app.database.models import Block, CollectionCheckpoint
from app.database.models.btbs import ResearchDataset

WHEN = datetime(2026, 11, 22, 21, 7, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_stored_window_is_versioned_and_a_later_block_is_rejected() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                ceiling = session.get(CollectionCheckpoint, CANDLES)
                assert ceiling is not None and ceiling.last_block == CHECKPOINT
                first = session.scalar(select(func.min(Block.block_number)))
                assert first == 9_549_351
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                assert dataset.status == "accepted"
                assert dataset.checkpoint_block == CHECKPOINT
                assert dataset.to_block == CHECKPOINT
                assert dataset.execution_enabled is False
                assert dataset.coverage["blocks"]["gap"] == 0
                assert dataset.coverage["regimes"]["rows"] == 0
                assert dataset.coverage["candles"]["5m"]["buckets"] == 247
                assert dataset.coverage["candles"]["5m"]["open_buckets_excluded"] == 0
                assert dataset.coverage["pools"]["null_spot"] == 0
                assert dataset.coverage["lifecycles"]["eligible"] > 0
                assert dataset.source_start is not None and dataset.source_end is not None
                latest = datetime.fromisoformat(dataset.coverage["candles"]["5m"]["max_bucket"])
                assert latest + timedelta(seconds=300) <= dataset.source_end
                again = build(session, Request(first, CHECKPOINT), WHEN + timedelta(minutes=1))
                assert again.id == dataset.id and again.checksum == dataset.checksum
                assert again.built_at == WHEN
                later = build(session, Request(first, CHECKPOINT + 1), WHEN)
                assert later.status == "rejected" and later.rejection == "beyond_checkpoint"
                assert later.execution_enabled is False
                regimes = build(session, Request(first, CHECKPOINT, DEFAULT_FEATURES + ("market_regimes",)), WHEN)
                assert regimes.status == "rejected" and regimes.rejection == "regimes_absent"
                assert session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) == 1
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
    finally:
        engine.dispose()
