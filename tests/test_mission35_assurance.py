"""Lifecycle assurance stays not_authorized. No lifecycle is certified. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_lifecycle import ASSURANCE_VERSION, record_cycle_assurance
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 20, 3, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_lifecycle_assurance_stays_unauthorized() -> None:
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
                    record_cycle_assurance(session, "  ", WHEN)
                row = record_cycle_assurance(session, "research-operator", WHEN)
                again = record_cycle_assurance(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == ASSURANCE_VERSION and row.state == "not_authorized"
                assert row.scope == "research database" and row.certified is False
                assert row.authorizes_live is False and row.activates_strategy is False
                assert "does not certify a lifecycle" in row.evidence and "does not authorize live trading" in row.evidence
                assert "CERTIFIED" not in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_cycle_assurance")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'VALIDATED'")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'RESEARCH'")).scalar_one() == 12
            assert connection.execute(text("SELECT count(*) FROM btss.strategy_versions WHERE code_hash = '0'")).scalar_one() == 12
            assert connection.execute(text("SELECT count(*) FROM btss.strategy_signals WHERE validation_status = 'UNVALIDATED'")).scalar_one() == 1536
            assert connection.execute(text("SELECT to_regclass('btbs.governance_versions')")).scalar_one() is None
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
