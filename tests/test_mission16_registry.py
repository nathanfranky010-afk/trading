"""The certification registry stores every requirement as unevaluated. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import REQUIREMENTS, RULE_VERSION, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import CertificationRequirement, CertificationResult

WHEN = datetime(2026, 11, 23, 11, 50, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_registry_stores_no_pass() -> None:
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
                    register(session, "  ", WHEN)
                rows = register(session, "research-operator", WHEN)
                again = register(session, "research-operator", WHEN)
                assert [row.id for row in again] == [row.id for row in rows]
                assert len(rows) == len(REQUIREMENTS)
                assert {row.state for row in rows} == {"NOT_EVALUATED"}
                assert all(row.rule_version == RULE_VERSION and row.expires_at is None for row in rows)
                assert all(row.evidence == "no certification evidence is stored" for row in rows)
                assert all(row.environment == "btis_test" and row.execution_enabled is False for row in rows)
                codes = {
                    session.get(CertificationRequirement, row.requirement_id).code: session.get(CertificationRequirement, row.requirement_id)
                    for row in rows
                }
                assert codes["chain_continuity"].critical is True
                assert codes["governance_gate"].critical is True
                assert codes["signing_isolation"].owner == "BTES"
                assert codes["release_decision"].depends_on == "all critical requirements"
                assert codes["ingestion_latency"].critical is False
                assert session.scalar(select(func.count()).select_from(CertificationResult).where(CertificationResult.state == "PASS")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_requirements")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
