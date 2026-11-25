"""Requirements stay NOT_EVALUATED. Mission 05 stays missing. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.platform_acceptance import REQUIREMENTS_VERSION, record_platform_requirements
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 19, 40, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url

def _finish(connection, table: str) -> None:
    assert connection.execute(text(f"SELECT count(*) FROM btbs.{table}")).scalar_one() == 0
    assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'VALIDATED'")).scalar_one() == 0
    assert "ResearchApproval" not in (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")
    job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
    assert job.cursor == "9544050" and job.status == "paused"
    assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0337_runtime_decoder_status"


def test_requirements_stay_unevaluated() -> None:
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
                    record_platform_requirements(session, "  ", WHEN)
                row = record_platform_requirements(session, "research-operator", WHEN)
                again = record_platform_requirements(session, "research-operator", WHEN)
                assert again.id == row.id
                from sqlalchemy import select
                from app.database.models.btbs import PlatformMission
                missions = list(session.scalars(select(PlatformMission).where(PlatformMission.requirement_id == row.id)))
                assert row.rule_version == REQUIREMENTS_VERSION and row.state == "NOT_EVALUATED"
                assert row.trace_complete is False and row.mission_rows == 38 and len(missions) == 38
                missing = [item for item in missions if item.mission_number == 5]
                assert len(missing) == 1 and missing[0].implementation_state == "missing"
                assert all(item.acceptance_state == "not_certified" for item in missions)
                assert all(item.execution_enabled is False for item in missions)
                assert "CERTIFIED" not in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            _finish(connection, "platform_requirements")
            assert connection.execute(text("SELECT count(*) FROM btbs.platform_missions")).scalar_one() == 0
    finally:
        engine.dispose()

