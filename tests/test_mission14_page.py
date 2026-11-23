"""The simulations page shows a stored monitor and leaves an empty one empty. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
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
from app.database.models import Block

WHEN = datetime(2026, 11, 22, 22, 28, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_page_shows_the_stored_monitor_and_writes_nothing() -> None:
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
                client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
                before = client.get("/btbs")
                assert before.status_code == 200
                assert "No stored monitor." in before.text
                assert 'method="post"' not in before.text
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bind(session, dataset, WHEN)
                freeze(session, dataset, "research-operator", WHEN)
                evaluate(session, dataset, "research-operator", WHEN)
                detect(session, dataset, "research-operator", WHEN)
                observe(session, dataset, "research-operator", WHEN)
                apply(session, dataset, "research-operator", WHEN)
                place(session, dataset, "research-operator", WHEN)
                raise_alerts(session, dataset, WHEN)
                page = client.get("/btbs")
                assert page.status_code == 200
                assert "No stored monitor." not in page.text
                assert "INSUFFICIENT_DATA" in page.text
                assert "data_quality" in page.text
                assert "block" in page.text and "missing_expiry" in page.text
                assert "CANDIDATE" in page.text
                assert "analytics_checkpoint_behind" in page.text
                assert "withheld" in page.text
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.monitoring_baselines")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.operational_incidents")).scalar_one() == 0
    finally:
        engine.dispose()
