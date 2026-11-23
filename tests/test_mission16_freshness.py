"""The analytics lag is stored as a failure. Recovery time stays unevaluated. The write rolls back."""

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
from app.backtesting.certification import FRESHNESS_VERSION, certify_freshness, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint, OperationalIncident

WHEN = datetime(2026, 11, 23, 12, 4, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_analytics_lag_fails_and_recovery_time_stays_unevaluated() -> None:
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
                with pytest.raises(ConfigError, match="registry"):
                    certify_freshness(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                live = session.get(CollectionCheckpoint, INGESTION)
                candles = session.get(CollectionCheckpoint, CANDLES)
                assert live is not None and candles is not None
                lag = int(live.last_block) - int(candles.last_block)
                assert lag == 2_904
                row = certify_freshness(session, "research-operator", WHEN)
                again = certify_freshness(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.state == "FAIL" and row.rule_version == FRESHNESS_VERSION
                assert row.evidence == (
                    f"analytics lag {lag}; live {live.last_block}; analytics {candles.last_block}; "
                    "BTAS BLOCKED; recovery time NOT_EVALUATED"
                )
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(OperationalIncident)) == 1
                incident = session.scalar(select(OperationalIncident))
                assert incident is not None
                assert incident.name == "analytics_checkpoint_behind" and incident.state == "open"
                assert session.get(CollectionCheckpoint, INGESTION).last_block == live.last_block
                assert session.get(CollectionCheckpoint, CANDLES).last_block == candles.last_block
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btis.operational_incidents")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
