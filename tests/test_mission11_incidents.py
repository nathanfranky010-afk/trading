"""An incident opens once. Acknowledgement, resolution, and suppression stay on that cause."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import OperationalIncident
from app.database.models.btes import ExecutionCheckpoint
from app.monitoring.incidents import acknowledge, collect, record, resolve, suppress

WHEN = datetime(2026, 11, 22, 21, 40, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_repeated_cause_stays_one_open_incident() -> None:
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
                drafts = collect(session, WHEN)
                assert any(row.name == "checkpoint_stalled" for row in drafts)
                assert all(row.action and row.severity in {"warning", "critical"} for row in drafts)
                opened = record(session, drafts, WHEN)
                assert opened == len(drafts)
                assert record(session, drafts, WHEN + timedelta(minutes=1)) == 0
                stalled = session.scalars(select(OperationalIncident).where(OperationalIncident.name == "checkpoint_stalled")).one()
                assert stalled.first_observed_at == WHEN
                assert stalled.observed_at == WHEN + timedelta(minutes=1)
                assert stalled.execution_enabled is False
                acknowledge(session, stalled.id, WHEN + timedelta(minutes=2))
                assert stalled.state == "acknowledged" and stalled.first_observed_at == WHEN
                with pytest.raises(ConfigError, match="acknowledge"):
                    acknowledge(session, stalled.id, WHEN)
                resolve(session, stalled.id, WHEN + timedelta(minutes=3))
                assert stalled.state == "resolved"
                again = [row for row in drafts if row.name == "checkpoint_stalled"]
                assert record(session, again, WHEN + timedelta(minutes=4)) == 1
                suppress(session, "checkpoint_stalled", WHEN + timedelta(hours=1), WHEN + timedelta(minutes=5))
                assert record(session, again, WHEN + timedelta(minutes=6)) == 0
                point = session.get(ExecutionCheckpoint, 1)
                if point is None:
                    session.add(ExecutionCheckpoint(id=1, halted=True, last_sequence=None, updated_at=WHEN, execution_enabled=False))
                else:
                    point.halted = True
                session.flush()
                halt = [row for row in collect(session, WHEN) if row.name == "emergency_halt"]
                assert halt and halt[0].action == "Leave the dry-run halt in place."
                assert session.scalar(select(func.count()).select_from(OperationalIncident).where(OperationalIncident.execution_enabled.is_(True))) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btis.operational_incidents")).scalar_one() == 0
    finally:
        engine.dispose()
