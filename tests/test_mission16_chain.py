"""The stored block gap fails continuity. The reading rolls back and writes no block."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import CHAIN_VERSION, certify_chain, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block, CollectionJob
from app.database.models.btbs import CertificationRequirement, CertificationResult

WHEN = datetime(2026, 11, 23, 11, 52, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_stored_gap_fails_continuity() -> None:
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
                    certify_chain(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                blocks_before = session.scalar(select(func.count()).select_from(Block))
                continuity, runtime = certify_chain(session, "research-operator", WHEN)
                again, runtime_again = certify_chain(session, "research-operator", WHEN)
                assert again.id == continuity.id and runtime_again.id == runtime.id
                assert continuity.state == "FAIL" and continuity.rule_version == CHAIN_VERSION
                assert continuity.evidence.startswith("gap of ")
                assert "cursor" in continuity.evidence and continuity.execution_enabled is False
                job = session.get(CollectionJob, 109)
                assert job is not None and job.cursor is not None and job.cursor in continuity.evidence
                assert session.scalar(select(func.count()).select_from(Block)) == blocks_before
                assert runtime.state == "FAIL"
                assert "unsupported 0" in runtime.evidence
                assert "no row reaches spec 493" in runtime.evidence
                assert "labeled 493: 3" in runtime.evidence
                assert "PASS" not in {continuity.state, runtime.state}
                registry = session.scalar(
                    select(CertificationResult)
                    .join(CertificationRequirement, CertificationRequirement.id == CertificationResult.requirement_id)
                    .where(
                        CertificationRequirement.code == "chain_continuity",
                        CertificationResult.rule_version == "m16-cert-v1",
                    )
                )
                assert registry is not None and registry.state == "NOT_EVALUATED"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
