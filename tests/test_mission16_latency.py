"""Unmeasured latencies stay unevaluated. No throughput target is stored. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import LATENCY_VERSION, certify_latency, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import CertificationRequirement

WHEN = datetime(2026, 11, 23, 12, 9, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_unmeasured_latencies_stay_unevaluated() -> None:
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
                    certify_latency(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                rows = certify_latency(session, "research-operator", WHEN)
                again = certify_latency(session, "research-operator", WHEN)
                assert [row.id for row in again] == [row.id for row in rows]
                assert len(rows) == 5
                codes = [session.get(CertificationRequirement, row.requirement_id).code for row in rows]
                assert codes == [
                    "ingestion_latency",
                    "analytics_latency",
                    "signal_latency",
                    "risk_latency",
                    "paper_latency",
                ]
                assert {row.state for row in rows} == {"NOT_EVALUATED"}
                assert all(row.rule_version == LATENCY_VERSION and row.evidence == "not measured" for row in rows)
                assert all(row.execution_enabled is False for row in rows)
                assert all(not any(character.isdigit() for character in row.evidence) for row in rows)
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
