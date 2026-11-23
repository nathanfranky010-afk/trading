"""Protection stays untransitioned. Exposure is not increased. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.stress_intelligence import PROTECTION_VERSION, record_protection
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import MonitoringLifecycle

WHEN = datetime(2026, 11, 23, 13, 21, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_protection_is_not_transitioned() -> None:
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
                    record_protection(session, "  ", WHEN)
                row = record_protection(session, "research-operator", WHEN)
                again = record_protection(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == PROTECTION_VERSION
                assert row.state == "not_transitioned"
                assert row.lifecycle_rows == 0
                assert row.exposure_increased is False and row.exposure_rao is None
                assert "NORMAL and PROTECT are not stored states" in row.evidence
                assert "reactivate raises approval" in row.evidence
                watched = int(
                    session.scalar(
                        select(func.count())
                        .select_from(MonitoringLifecycle)
                        .where(MonitoringLifecycle.state.in_(("WATCH", "SUSPENDED")))
                    )
                    or 0
                )
                assert watched == 0
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.protection_readings")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
