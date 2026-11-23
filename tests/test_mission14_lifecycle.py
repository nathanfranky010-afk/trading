"""Candidates stay out of paper, and a suspension is not reopened. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.adaptive import apply
from app.backtesting.baseline import freeze
from app.backtesting.dataset import Request, build
from app.backtesting.drift import detect
from app.backtesting.hypotheses import bind
from app.backtesting.lifecycle import open_position, place, reactivate, suspend
from app.backtesting.performance import evaluate
from app.backtesting.quality import observe
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAccount
from app.database.models.btss import Strategy
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 22, 25, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_candidate_can_be_suspended_and_cannot_reopen() -> None:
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
                evaluate(session, dataset, "research-operator", WHEN)
                detect(session, dataset, "research-operator", WHEN)
                observe(session, dataset, "research-operator", WHEN)
                apply(session, dataset, "research-operator", WHEN)
                rows = {row.hypothesis_name: row for row in place(session, dataset, "research-operator", WHEN)}
                again = {row.hypothesis_name: row for row in place(session, dataset, "research-operator", WHEN)}
                assert set(rows) == {"buy_and_hold", "hold_tao", "mean_reversion", "momentum"}
                assert all(row.state == "CANDIDATE" and again[name].id == row.id for name, row in rows.items())
                assert all(row.reason == "no paper account is open" and row.execution_enabled is False for row in rows.values())
                suspended = suspend(session, dataset, "momentum", "research-operator", WHEN)
                repeat = suspend(session, dataset, "momentum", "research-operator", WHEN)
                assert repeat.id == suspended.id and suspended.state == "SUSPENDED"
                with pytest.raises(ConfigError, match="approval"):
                    reactivate(session, dataset, "momentum")
                with pytest.raises(ConfigError, match="suspended"):
                    open_position(session, dataset, "momentum")
                assert session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) == 0
                assert session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) == 12
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.monitoring_lifecycles")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'VALIDATED'")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
