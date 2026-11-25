"""Paper simulation is a mode on a virtual account. It does not arm, approve risk, or call execution."""

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btps import PaperWorker
from app.paper.account import open_account
from app.paper.boundary import PaperAuthorization, authorize

WHEN = datetime(2026, 11, 25, 14, 30, tzinfo=timezone.utc)
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_paper_code_does_not_reach_a_live_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*_args, **_kwargs):
        raise AssertionError("live adapter")

    monkeypatch.setattr("app.execution.unsigned.prepare", refused)
    monkeypatch.setattr("app.execution.lifecycle.prepare", refused)
    source = "\n".join(path.read_text() for path in Path("app/paper").glob("*.py"))
    for banned in ("bittensor", "submit_", "app.execution", "sim_swap"):
        assert banned not in source
    with pytest.raises(ConfigError, match="execution_disabled"):
        PaperAuthorization("HISTORICAL_REPLAY", 1, "run", True)


def test_a_mode_does_not_arm_or_set_a_risk_budget() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            account = open_account(session, "boundary-paper", 100 * TAO, WHEN)
            session.add(
                PaperWorker(
                    account_id=account.account_id,
                    status="paused",
                    requested_rao=10 * TAO,
                    risk_budget=None,
                    stop_distance=None,
                    last_block=None,
                    last_signal_id=None,
                    execution_enabled=False,
                    updated_at=WHEN,
                )
            )
            session.flush()
            grant = authorize(session, "REALTIME_PAPER", account.account_id, "boundary-run")
            worker = session.get(PaperWorker, account.account_id)
            assert grant.mode == "REALTIME_PAPER" and grant.run_id == "boundary-run" and grant.execution_enabled is False
            assert worker is not None and worker.status == "paused"
            assert worker.risk_budget is None and worker.stop_distance is None and worker.execution_enabled is False
            with pytest.raises(ConfigError, match="wallet"):
                open_account(session, "5" + ("A" * 47), TAO, WHEN)
            with pytest.raises(ConfigError, match="run_id"):
                authorize(session, "HISTORICAL_REPLAY", account.account_id, "https://example.invalid/run")
            transaction.rollback()
    finally:
        engine.dispose()
