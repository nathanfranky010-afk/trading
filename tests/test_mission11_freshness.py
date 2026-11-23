"""Freshness checks read stored rows and do not advance a checkpoint."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.database.models import CollectionCheckpoint
from app.monitoring.freshness import inspect_freshness

WHEN = datetime(2026, 11, 22, 21, 0, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_freshness_reports_the_stored_gap_and_writes_nothing() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with Session(engine) as session:
            live = session.get(CollectionCheckpoint, "live_blocks")
            trades = session.get(CollectionCheckpoint, "analytics_trades")
            assert live is not None and live.last_block is not None
            assert trades is not None and trades.last_block is not None
            before = live.last_block
            checks = {row.name: row for row in inspect_freshness(session, WHEN)}
            assert session.get(CollectionCheckpoint, "live_blocks").last_block == before
            assert checks["stored_window"].status == "HEALTHY"
            assert checks["duplicate_hashes"].status == "HEALTHY"
            assert checks["parent_links"].status == "HEALTHY"
            assert checks["checkpoint_blocks"].status == "HEALTHY"
            assert checks["runtime"].status == "HEALTHY"
            assert checks["signal_lineage"].status == "HEALTHY"
            assert checks["chain_freshness"].status == "BLOCKED"
            gap = live.last_block - trades.last_block
            assert checks["analytics_lag"].status == "BLOCKED"
            assert f"{gap} blocks behind" in checks["analytics_lag"].detail
            assert checks["analytical_dependencies"].status == "BLOCKED"
            assert "289" in checks["analytical_dependencies"].detail
            assert checks["signal_freshness"].status == "BLOCKED"
            assert checks["risk_expiry"].status == "BLOCKED"
            assert checks["paper_freshness"].status == "UNKNOWN"
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btis.operational_status")).scalar_one() == 0
    finally:
        engine.dispose()
