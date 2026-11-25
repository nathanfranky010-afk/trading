"""The reliability contract stays uncontracted. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.service_reliability import CONTRACT_VERSION, record_reliability_contract
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 20, 30, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_reliability_contract_stays_uncontracted() -> None:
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
                    record_reliability_contract(session, "  ", WHEN)
                row = record_reliability_contract(session, "research-operator", WHEN)
                again = record_reliability_contract(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == CONTRACT_VERSION
                assert row.state == "uncontracted" and row.scope == "research database"
                assert row.owner is None and row.slo_objective is None and row.error_budget is None
                assert row.heartbeat_seconds == 90 and row.stall_seconds == 180 and row.lag_alert_blocks == 10
                assert "not an approved service objective" in row.evidence
                assert "://" not in row.evidence and "CERTIFIED" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.reliability_contracts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'VALIDATED'")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0337_runtime_decoder_status"
    finally:
        engine.dispose()
