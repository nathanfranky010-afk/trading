"""Liquidity crisis stays unapplied. A stored impact of zero is not an exit cost. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.stress_intelligence import LIQUIDITY_VERSION, record_liquidity_crisis
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 13, 18, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_liquidity_crisis_is_not_applied() -> None:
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
                    record_liquidity_crisis(session, "  ", WHEN)
                row = record_liquidity_crisis(session, "research-operator", WHEN)
                again = record_liquidity_crisis(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == LIQUIDITY_VERSION
                assert row.status == "not_applied"
                assert row.quotes_checked == 6 and row.quotes_matched == 6 and row.quotes_unevaluated == 0
                assert row.zero_impacts == 5 and row.null_impacts == 1
                assert row.capacity_rao is None and row.impact_measured is False
                assert "not an exit cost" in row.evidence and "capacity empty" in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.liquidity_crisis")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
