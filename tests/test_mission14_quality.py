"""A missing regime stays a data-quality reading. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.baseline import freeze
from app.backtesting.dataset import Request, build
from app.backtesting.drift import detect
from app.backtesting.hypotheses import bind
from app.backtesting.performance import evaluate
from app.backtesting.quality import observe
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block

WHEN = datetime(2026, 11, 22, 22, 19, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
LIVE = 9_558_473


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_regime_gap_is_data_quality() -> None:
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
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bind(session, dataset, WHEN)
                freeze(session, dataset, "research-operator", WHEN)
                evaluate(session, dataset, "research-operator", WHEN)
                with pytest.raises(ConfigError, match="drift"):
                    observe(session, dataset, "research-operator", WHEN)
                detect(session, dataset, "research-operator", WHEN)
                row = observe(session, dataset, "research-operator", WHEN)
                again = observe(session, dataset, "research-operator", WHEN)
                assert again.id == row.id
                assert row.status == "data_quality"
                assert row.regime_label is None
                assert row.regime_rows == 0 and row.correlation_rows == 0
                assert row.checkpoint_block == CHECKPOINT
                assert row.analytics_block == CHECKPOINT and row.live_block == LIVE
                assert row.lag_blocks == LIVE - CHECKPOINT
                assert "needs 289 closed 5m buckets" in row.reason
                assert "no regime row is stored through the checkpoint" in row.reason
                assert "the analytics checkpoint is behind the stored head" in row.reason
                assert "bullish" not in row.reason and "bearish" not in row.reason
                assert row.execution_enabled is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.monitoring_quality")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
