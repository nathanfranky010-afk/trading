"""An insufficient drift sample opens no drift incident. The write rolls back."""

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
from app.backtesting.alerts import raise_alerts
from app.backtesting.baseline import freeze
from app.backtesting.dataset import Request, build
from app.backtesting.drift import detect
from app.backtesting.hypotheses import bind
from app.backtesting.lifecycle import place
from app.backtesting.performance import evaluate
from app.backtesting.quality import observe
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block, OperationalIncident

WHEN = datetime(2026, 11, 22, 22, 27, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_an_insufficient_sample_does_not_open_a_second_incident() -> None:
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
                with pytest.raises(ConfigError, match="lifecycle"):
                    raise_alerts(session, dataset, WHEN)
                place(session, dataset, "research-operator", WHEN)
                assert raise_alerts(session, dataset, WHEN) == 1
                assert raise_alerts(session, dataset, WHEN) == 0
                rows = list(session.scalars(select(OperationalIncident)))
                assert len(rows) == 1
                assert rows[0].name == "analytics_checkpoint_behind"
                assert rows[0].state == "open" and rows[0].execution_enabled is False
                assert rows[0].action == "Read the stored evidence. Nothing was restarted."
                assert "behind the stored head" in rows[0].evidence
                assert session.scalar(select(func.count()).select_from(OperationalIncident).where(OperationalIncident.name == "drift")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btis.operational_incidents")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
