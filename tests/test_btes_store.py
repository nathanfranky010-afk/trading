"""Dry-run rows stay on btis_test and roll back. A completion is stored once."""

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.database.models.btes import ExecutionCall, ExecutionCheckpoint, ExecutionEvent, ExecutionOrder
from app.execution.lifecycle import Machine
from app.execution.policy import ExecutionPolicy
from app.execution.store import load, save
from app.execution.unsigned import ObservedCall, prepare
from tests.test_btes_policy import WHEN, _request

OBSERVED = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_dry_run_is_stored_once_and_rolls_back() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    policy = ExecutionPolicy()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            machine = Machine()
            step = machine.advance(policy, _request(), WHEN, OBSERVED)
            assert step.order is not None and step.order.intent_id is not None
            machine.advance(policy, _request(verdict="REJECT", decision_id="other"), WHEN, OBSERVED)
            prepared = prepare(policy, _request(), OBSERVED)
            assert prepared.call is not None
            added = save(
                session,
                machine,
                WHEN,
                {"decision": _request(), "other": _request(verdict="REJECT", decision_id="other")},
                {step.order.intent_id: prepared.call},
            )
            assert added == len(machine.events)
            assert save(session, machine, WHEN) == 0
            stored = session.get(ExecutionOrder, "decision")
            assert stored is not None
            assert stored.state == "DRY_RUN_COMPLETE"
            assert stored.execution_enabled is False
            assert stored.policy_version == "btes-policy-v1"
            assert int(stored.permitted_rao) == _request().permitted_rao
            call = session.get(ExecutionCall, step.order.intent_id)
            assert call is not None and call.fee_rao is not None and call.complete is True
            assert call.call_name == "add_stake_limit" and call.execution_enabled is False
            assert session.scalar(select(func.count()).select_from(ExecutionEvent).where(ExecutionEvent.state == "DRY_RUN_COMPLETE")) == 1
            reloaded = load(session)
            reloaded.advance(policy, _request(), WHEN, OBSERVED)
            assert save(session, reloaded, WHEN) == 0
            rejected = session.get(ExecutionOrder, "other")
            assert rejected is not None and rejected.intent_id is None and rejected.state == "REJECTED"
            halted = load(session)
            halted.halt(WHEN)
            save(session, halted, WHEN)
            checkpoint = session.get(ExecutionCheckpoint, 1)
            assert checkpoint is not None and checkpoint.halted is True and checkpoint.execution_enabled is False
            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.add(
                        ExecutionOrder(
                            order_key="live",
                            state="CREATED",
                            reason="created",
                            retry="needs_input",
                            intent_id=None,
                            policy_version=None,
                            decision_id=None,
                            signal_id=None,
                            spec_version=None,
                            block_number=None,
                            action=None,
                            permitted_rao=None,
                            execution_enabled=True,
                        )
                    )
                    session.flush()
            transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btes.execution_orders")).scalar_one() == 0
    finally:
        engine.dispose()
