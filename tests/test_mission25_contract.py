"""Quality contracts stay uncontracted. No quality score is stored. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_agents import ROLES
from app.backtesting.research_qa import CONTRACT_VERSION, OBLIGATIONS, record_contract
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 8, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_quality_contracts_stay_uncontracted() -> None:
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
                    record_contract(session, "  ", WHEN)
                row = record_contract(session, "research-operator", WHEN)
                again = record_contract(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == CONTRACT_VERSION and row.state == "uncontracted"
                assert row.roles == ROLES and row.role_count == 9 and row.abstained is True
                assert row.obligations == OBLIGATIONS and row.obligations_met is False and row.eligible is False
                assert row.budget_limit is None and row.timeout_seconds is None and row.memory_quota is None
                assert row.quality_score is None
                assert "no quality score is stored" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.qa_contracts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
