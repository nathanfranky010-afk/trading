"""Drift stays insufficient below two closed trades. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.baseline import freeze
from app.backtesting.dataset import Request, build
from app.backtesting.drift import detect
from app.backtesting.hypotheses import bind
from app.backtesting.performance import evaluate
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btrs import RiskDecision
from app.database.models.btps import PaperAccount

WHEN = datetime(2026, 11, 22, 22, 17, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_drift_is_insufficient_and_opens_no_risk_decision() -> None:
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
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bind(session, dataset, WHEN)
                freeze(session, dataset, "research-operator", WHEN)
                with pytest.raises(ConfigError, match="evaluation"):
                    detect(session, dataset, "research-operator", WHEN)
                evaluate(session, dataset, "research-operator", WHEN)
                rows = detect(session, dataset, "research-operator", WHEN)
                again = detect(session, dataset, "research-operator", WHEN)
                assert [row.id for row in again] == [row.id for row in rows]
                assert len(rows) == 4
                assert all(row.status == "INSUFFICIENT_DATA" for row in rows)
                assert all(row.closed_trades == 0 and row.risk_decision_id is None for row in rows)
                assert all(row.reason == "fewer than 2 closed trades; a stored loss is not drift" for row in rows)
                assert all("19248739" not in row.reason for row in rows)
                methods = {item["name"]: item["status"] for item in rows[0].methods}
                assert methods["cusum"] == "unavailable"
                assert methods["rolling_comparison"] == "INSUFFICIENT_DATA"
                assert all(row.execution_enabled is False for row in rows)
                assert session.scalar(select(func.count()).select_from(RiskDecision)) == 0
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.monitoring_drift")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_decisions")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
