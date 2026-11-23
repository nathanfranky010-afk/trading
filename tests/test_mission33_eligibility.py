"""Eligibility stays ineligible. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.portfolio_construction import ELIGIBILITY_VERSION, record_candidate_eligibility
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 19, 11, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_eligibility_stays_ineligible() -> None:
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
                    record_candidate_eligibility(session, "  ", WHEN)
                row = record_candidate_eligibility(session, "research-operator", WHEN)
                again = record_candidate_eligibility(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == ELIGIBILITY_VERSION
                assert row.state == "ineligible"
                assert row.research_strategies == 12 and row.validated_strategies == 0
                assert row.signal_rows == 1536 and row.unvalidated_signals == 1536
                assert row.dataset_rows == 0 and row.candidate_rows == 0
                assert row.data_certifications == 0 and row.simulation_certifications == 0
                assert "://" not in row.evidence and "CERTIFIED" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.construction_eligibility")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'RESEARCH'")).scalar_one() == 12
            assert connection.execute(text("SELECT count(*) FROM btss.strategy_signals WHERE validation_status = 'UNVALIDATED'")).scalar_one() == 1536
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
