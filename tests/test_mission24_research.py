"""The research agent stays unauthorized. No hypothesis is bound. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_agents import RESEARCH_VERSION, record_research
from app.backtesting.research_orchestration import TEMPLATES
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 16, 58, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_research_agent_is_not_authorized() -> None:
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
                    record_research(session, "  ", WHEN)
                row = record_research(session, "research-operator", WHEN)
                again = record_research(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RESEARCH_VERSION and row.state == "not_authorized"
                assert row.templates == TEMPLATES and row.campaigns == 0 and row.bound_hypotheses == 0
                assert row.authorized is False
                assert "does not authorize its own campaign" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
                assert session.scalar(text("SELECT count(*) FROM btbs.research_campaigns")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.agent_research")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_hypotheses")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
