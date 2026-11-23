"""Evidence stays unverified. The missing paper outcome stays empty. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_qa import EVIDENCE_VERSION, record_evidence
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 10, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_evidence_stays_unverified() -> None:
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
                    record_evidence(session, "  ", WHEN)
                row = record_evidence(session, "research-operator", WHEN)
                again = record_evidence(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == EVIDENCE_VERSION and row.state == "unverified"
                assert row.gap_after_block == 9_544_049 and row.gap_blocks == 5_301
                assert row.spec_494_blocks == 0 and row.observations == 0
                assert row.paper_accounts == 0 and row.paper_entries == 0
                assert row.fabricated is False and row.claim_supported is False and row.outcome_rao is None
                assert "no observation was fabricated" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.qa_evidence")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_fills")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
