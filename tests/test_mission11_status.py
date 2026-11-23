"""Operational status comes from stored samples. The write rolls back."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.database.models import CollectionCheckpoint, OperationalStatus, SystemHealth
from app.monitoring.status import evaluate, save

WHEN = datetime(2026, 11, 22, 21, 0, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_stored_samples_set_the_status_and_the_rows_roll_back() -> None:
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
                readings = {row.system: row for row in evaluate(session, WHEN)}
                assert readings["BTIS"].status == "BLOCKED" and readings["BTIS"].source_at is not None
                assert readings["BTAS"].status == "BLOCKED"
                assert readings["BTSS"].status == "BLOCKED"
                assert readings["BTRS"].status == "BLOCKED"
                assert readings["BTBS"].status == "UNKNOWN"
                assert readings["BTPS"].status == "UNKNOWN" and readings["BTPS"].source_at is None
                assert readings["BTES"].status == "UNKNOWN"
                assert save(session, list(readings.values()), WHEN) == 7
                stored = session.scalars(select(OperationalStatus).where(OperationalStatus.system == "BTIS")).one()
                assert stored.source_at == readings["BTIS"].source_at
                assert stored.observed_at == WHEN and stored.execution_enabled is False
                live = session.get(CollectionCheckpoint, "live_blocks")
                assert live is not None
                live.updated_at = WHEN
                session.add(
                    SystemHealth(
                        process="live",
                        sampled_at=WHEN,
                        chain_connected=True,
                        finalized_height=live.last_block,
                        committed_height=live.last_block,
                        lag_blocks=0,
                        database_ok=True,
                    )
                )
                session.flush()
                fresh = evaluate(session, WHEN)
                assert next(row for row in fresh if row.system == "BTIS").status == "HEALTHY"
                session.add(
                    SystemHealth(
                        process="live",
                        sampled_at=WHEN + timedelta(seconds=1),
                        chain_connected=True,
                        finalized_height=live.last_block,
                        committed_height=live.last_block,
                        lag_blocks=11,
                        database_ok=True,
                    )
                )
                session.flush()
                lagged = evaluate(session, WHEN + timedelta(seconds=1))
                assert next(row for row in lagged if row.system == "BTIS").status == "DEGRADED"
                session.add(
                    SystemHealth(
                        process="live",
                        sampled_at=WHEN + timedelta(seconds=2),
                        chain_connected=True,
                        lag_blocks=0,
                        database_ok=True,
                        last_error="ConnectionError: refused",
                    )
                )
                session.flush()
                failed = evaluate(session, WHEN + timedelta(seconds=2))
                assert next(row for row in failed if row.system == "BTIS").status == "FAILED"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btis.operational_status")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.system_health WHERE process = 'live' AND sampled_at >= :when"), {"when": WHEN}).scalar_one() == 0
    finally:
        engine.dispose()
