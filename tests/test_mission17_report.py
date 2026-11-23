"""The report is stored and not sent. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.champion import record_comparison
from app.backtesting.improvement import record_improvement
from app.backtesting.maintenance import renew
from app.backtesting.operations import review
from app.backtesting.promotion_request import request_promotion
from app.backtesting.reliability import record_reliability
from app.backtesting.report import RULE_VERSION, record_report
from app.backtesting.rollback import record_rollback
from app.backtesting.strategy_health import record_health
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 12, 42, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_report_is_not_sent() -> None:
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
                    record_report(session, "  ", WHEN)
                review(session, "research-operator", WHEN)
                renew(session, "research-operator", WHEN)
                record_health(session, "research-operator", WHEN)
                record_improvement(session, "research-operator", WHEN)
                record_comparison(session, "research-operator", WHEN)
                request_promotion(session, "research-operator", WHEN)
                record_rollback(session, "research-operator", WHEN)
                record_reliability(session, "research-operator", WHEN)
                row = record_report(session, "research-operator", WHEN)
                again = record_report(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.delivery == "not_sent" and row.recipient is None
                assert "review BLOCKED; lag 2904" in row.evidence
                assert "renewal FAIL" in row.evidence
                assert "health INSUFFICIENT_DATA" in row.evidence
                assert "research blocked" in row.evidence
                assert "comparison not_compared" in row.evidence
                assert "promotion refused" in row.evidence
                assert "rollback unavailable" in row.evidence
                assert "reliability NOT_EVALUATED; latency not measured" in row.evidence
                assert "delivery not_sent" in row.evidence
                assert "://" not in row.evidence
                assert row.execution_enabled is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.operational_reports")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
