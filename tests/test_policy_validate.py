"""Auto-validation skips unapproved versions before the batch limit."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.database.models import SubnetLifecycle
from app.database.models.btss import Strategy, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account
from app.paper.policy_validate import apply_new_signal_policy, set_auto_validation
from app.paper.worker import arm
from app.strategy.validation import approve_strategy, revoke_strategy, strategy_allows

WHEN = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = str(make_url(url).database or "")
    if name == "btis" or not name.endswith("_test"):
        pytest.fail("database name must end with _test and must not be btis")
    return url


def test_revoked_signals_do_not_fill_the_validation_batch() -> None:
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
            lifecycle_id = _lifecycle(session)
            held = _version(session, "held_back")
            kept = _version(session, "kept")
            approve_strategy(session, held.id, "Nathan", "fixture coverage", WHEN)
            approve_strategy(session, kept.id, "Nathan", "fixture coverage", WHEN)
            revoke_strategy(session, held.id, "Nathan", "held back", WHEN + timedelta(minutes=1))
            assert strategy_allows(session, held.id) == "unapproved_strategy"
            assert strategy_allows(session, kept.id) is None
            revoked_ids = [
                _buy(session, held, lifecycle_id, index, WHEN + timedelta(minutes=index + 1))
                for index in range(12)
            ]
            approved_ids = [
                _buy(session, kept, lifecycle_id, 100 + index, WHEN + timedelta(minutes=index))
                for index in (1, 7, 20)
            ]
            _buy(session, kept, lifecycle_id, 0, WHEN - timedelta(minutes=1), signal_id="before-since")
            _signal(session, kept, lifecycle_id, "kept-sell", "SELL", WHEN + timedelta(minutes=2), "sell-input")
            account = open_account(session, "validate-approved", 100 * TAO, WHEN)
            arm(session, account.account_id, TAO, None, None, WHEN)
            set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
            stored = apply_new_signal_policy(session, account.account_id, WHEN + timedelta(hours=1))
            assert stored == 3
            assert _statuses(session, approved_ids) == {"VALIDATED"}
            assert _statuses(session, revoked_ids) == {"UNVALIDATED"}
            assert _statuses(session, ["before-since", "kept-sell"]) == {"UNVALIDATED"}
            assert all(row.execution_enabled is False for row in session.scalars(select(StrategySignal)))
            approve_strategy(session, held.id, "Nathan", "restored", WHEN + timedelta(hours=2))
            assert strategy_allows(session, held.id) is None
            restored = apply_new_signal_policy(session, account.account_id, WHEN + timedelta(hours=2))
            assert restored == 10
            validated = [
                signal_id
                for signal_id in revoked_ids
                if session.get(StrategySignal, signal_id).validation_status == "VALIDATED"
            ]
            assert validated == revoked_ids[:10]
            assert session.get(StrategySignal, revoked_ids[10]).validation_status == "UNVALIDATED"
            assert session.get(StrategySignal, revoked_ids[10]).execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()


def _lifecycle(session: Session) -> int:
    row = SubnetLifecycle(
        netuid=9401,
        registered_at_block=1,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=1,
    )
    session.add(row)
    session.flush()
    return row.id


def _version(session: Session, name: str) -> StrategyVersion:
    session.add(Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id=name, version="0", code_hash=name, config_hash=name, created_at=WHEN)
    session.add(version)
    session.flush()
    session.add(StrategyRun(version_id=version.id, evaluated_at=WHEN, status="completed"))
    session.flush()
    return version


def _buy(session: Session, version: StrategyVersion, lifecycle_id: int, index: int, moment: datetime, signal_id: str | None = None) -> str:
    signal_id = signal_id or f"{version.strategy_id}-{index}"
    _signal(session, version, lifecycle_id, signal_id, "BUY", moment, f"{version.strategy_id}-{index}")
    return signal_id


def _signal(
    session: Session,
    version: StrategyVersion,
    lifecycle_id: int,
    signal_id: str,
    action: str,
    moment: datetime,
    input_version: str,
) -> None:
    run_id = session.scalar(select(StrategyRun.id).where(StrategyRun.version_id == version.id))
    session.add(
        StrategySignal(
            signal_id=signal_id,
            run_id=run_id,
            version_id=version.id,
            lifecycle_id=lifecycle_id,
            netuid=9401,
            action=action,
            signal_score=None,
            score_is_probability=False,
            as_of_block=1_000 + hash(signal_id) % 100_000,
            as_of=moment,
            expires_at=None,
            reference_price_rao=None,
            entry_quote_rao=None,
            data_quality="fixture",
            validation_status="UNVALIDATED",
            execution_enabled=False,
            input_version=input_version,
        )
    )
    session.flush()


def _statuses(session: Session, signal_ids: list[str]) -> set[str]:
    return {session.get(StrategySignal, signal_id).validation_status for signal_id in signal_ids}
