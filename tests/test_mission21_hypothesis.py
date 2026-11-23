"""No hypothesis is registered. The four templates stay unbound. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_orchestration import HYPOTHESIS_VERSION, TEMPLATES, record_hypotheses
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 13, 58, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_hypotheses_stay_unregistered() -> None:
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
                    record_hypotheses(session, "  ", WHEN)
                row = record_hypotheses(session, "research-operator", WHEN)
                again = record_hypotheses(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == HYPOTHESIS_VERSION
                assert row.state == "not_registered"
                assert row.template_names == TEMPLATES and row.template_count == 4
                assert row.stored_hypotheses == 0 and row.bound_hypotheses == 0 and row.generated_hypotheses == 0
                assert row.duplicate_rows == 0 and row.approvals == 0 and row.trading_authority is False
                assert "a duplicate count is not a trading approval" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_hypothesis_registries")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_hypotheses")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_approvals")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
