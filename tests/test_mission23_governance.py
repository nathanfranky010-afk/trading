"""Learning governance stays FAIL. A clear scan does not authorize a release. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.learning import GOVERNANCE_VERSION, record_governance
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 16, 49, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_learning_governance_stays_failed() -> None:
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
                    record_governance(session, "  ", WHEN)
                row = record_governance(session, "research-operator", WHEN)
                again = record_governance(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == GOVERNANCE_VERSION and row.state == "FAIL"
                assert row.isolation_clear is True and row.governance_present is False
                assert row.decision_state == "FAIL" and row.release_state == "REJECTED"
                assert row.authorizes_release is False
                assert "signing scan clear" in row.evidence
                assert "learning does not authorize a release" in row.evidence
                assert "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_governance")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.paper_releases")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT to_regclass('btbs.governance_versions')")).scalar_one() is None
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
