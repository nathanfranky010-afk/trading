"""The operational review records the analytics lag and leaves strategies unchanged."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.pipeline import CANDLES, INGESTION
from app.backtesting.operations import RULE_VERSION, review
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint
from app.database.models.btss import Strategy

WHEN = datetime(2026, 11, 23, 12, 26, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_review_records_the_lag_and_does_not_change_a_strategy() -> None:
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
                with pytest.raises(ConfigError, match="operator"):
                    review(session, "  ", WHEN)
                live = session.get(CollectionCheckpoint, INGESTION)
                candles = session.get(CollectionCheckpoint, CANDLES)
                assert live is not None and candles is not None
                lag = int(live.last_block) - int(candles.last_block)
                assert lag == 2_904
                row = review(session, "research-operator", WHEN)
                again = review(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.btas_status == "BLOCKED"
                assert row.lag_blocks == lag
                assert row.live_block == int(live.last_block) and row.analytics_block == int(candles.last_block)
                assert row.schedule is None and row.recipient is None
                assert row.execution_enabled is False
                statuses = session.scalars(select(Strategy.status)).all()
                assert statuses == ["RESEARCH"] * 12
                assert session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.operational_reviews")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
