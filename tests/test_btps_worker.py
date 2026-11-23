"""The paper worker checkpoints signals and does not send a transaction."""

import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAlert, PaperAttempt, PaperEntry
from app.database.models.btss import Strategy, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account
from app.paper.worker import arm, emergency_stop, pause, require_test_database, resume, run_once

WHEN = datetime(2026, 11, 22, 17, 30, tzinfo=timezone.utc)
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_pause_and_stop_post_nothing_and_a_second_pass_does_not_repeat() -> None:
    source = Path("app/paper/worker.py").read_text() + Path("app/workers/paper.py").read_text()
    assert "bittensor" not in source
    assert "submit_" not in source
    assert "sim_swap" not in source
    with pytest.raises(ConfigError, match="_test"):
        require_test_database("postgresql://u@127.0.0.1/btis")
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
            account = open_account(session, "probe", 100 * TAO, WHEN)
            arm(session, account.account_id, 10 * TAO, Decimal("0.01"), Decimal("0.05"), WHEN)
            pause(session, account.account_id, WHEN)
            held = run_once(session, account.account_id, limit=2)
            assert held.status == "paused"
            assert held.processed == 0
            assert session.scalar(select(func.count()).select_from(PaperAlert).where(PaperAlert.code == "paused")) == 1
            resume(session, account.account_id, WHEN)
            first = run_once(session, account.account_id, limit=2)
            assert first.status == "running"
            assert first.processed == 2
            second = run_once(session, account.account_id, limit=2)
            assert second.processed == 2
            assert second.last_signal_id != first.last_signal_id
            assert session.scalar(select(func.count()).select_from(PaperAttempt).where(PaperAttempt.account_id == account.account_id)) == 4
            assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "buy")) == 0
            emergency_stop(session, account.account_id, WHEN)
            stopped = run_once(session, account.account_id, limit=2)
            assert stopped.status == "stopped"
            assert stopped.processed == 0
            assert session.scalar(select(func.count()).select_from(PaperAlert).where(PaperAlert.code == "stopped")) == 1
            with pytest.raises(ConfigError, match="stopped"):
                resume(session, account.account_id, WHEN)
            _missing_block_pauses(session)
            transaction.rollback()
    finally:
        engine.dispose()


def _missing_block_pauses(session: Session) -> None:
    minimum = session.scalar(select(func.min(Block.block_number)))
    assert minimum is not None and minimum > 1
    session.add(Strategy(id="btps_worker_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id="btps_worker_probe", version="0", code_hash="probe", config_hash="probe", created_at=WHEN)
    session.add(version)
    session.flush()
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, status="completed")
    session.add(run)
    session.flush()
    session.add(
        StrategySignal(
            signal_id="btps-missing-block",
            run_id=run.id,
            version_id=version.id,
            lifecycle_id=session.scalar(select(func.min(StrategySignal.lifecycle_id))),
            netuid=1,
            action="HOLD",
            signal_score=None,
            score_is_probability=False,
            as_of_block=minimum - 1,
            as_of=WHEN,
            expires_at=None,
            reference_price_rao=None,
            entry_quote_rao=None,
            data_quality="fixture",
            validation_status="UNVALIDATED",
            execution_enabled=False,
            input_version="btps-worker",
        )
    )
    session.flush()
    account = open_account(session, "gap", 100 * TAO, WHEN)
    arm(session, account.account_id, 10 * TAO, None, None, WHEN)
    paused = run_once(session, account.account_id, limit=5)
    assert paused.status == "paused"
    assert paused.reason == "missing_block"
    assert paused.processed == 0
    assert session.scalar(select(func.count()).select_from(PaperAlert).where(PaperAlert.account_id == account.account_id, PaperAlert.code == "missing_block")) == 1
    assert session.scalar(select(func.count()).select_from(PaperAttempt).where(PaperAttempt.account_id == account.account_id)) == 0
