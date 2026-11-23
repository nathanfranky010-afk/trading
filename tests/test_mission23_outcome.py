"""The paper outcome stays unreconciled. Signal times stay on the signals. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.learning import OUTCOME_VERSION, record_outcome
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 14, 45, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_outcome_stays_unreconciled() -> None:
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
                    record_outcome(session, "  ", WHEN)
                row = record_outcome(session, "research-operator", WHEN)
                again = record_outcome(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == OUTCOME_VERSION and row.state == "unreconciled"
                assert row.paper_accounts == 0 and row.journal_entries == 0 and row.paper_fills == 0 and row.paper_legs == 0
                assert row.unvalidated_signals == 1536 and row.validated_signals == 0 and row.probability_signals == 0
                assert row.event_time is None and row.observation_time is None and row.availability_time is None
                assert len(row.fingerprint) == 64 and row.fingerprint in row.evidence
                assert "score is not a probability" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.learning_outcomes")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_fills")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategy_signals WHERE validation_status = 'VALIDATED'")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
