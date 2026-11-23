"""Dry-run regression. A refusal is stored without a completion, and nothing is signed."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btes import ExecutionCall, ExecutionEvent, ExecutionOrder
from app.execution.lifecycle import Machine
from app.execution.policy import ExecutionPolicy
from app.execution.store import load, save
from app.execution.unsigned import ObservedCall, prepare
from tests.test_btes_policy import SIZE, WHEN, _request

OBSERVED = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)
PHRASE = "one two three four five six seven eight nine ten eleven twelve"


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_dry_run_package_cannot_sign() -> None:
    files = list(Path("app/execution").glob("*.py")) + [Path("app/api/btes_page.py")]
    source = "\n".join(path.read_text() for path in files)
    for banned in ("import bittensor", "submit_", "sign_", "sim_swap", "create_engine", "PRIVATE_KEY"):
        assert banned not in source
    assert '@app.post("/btes"' not in Path("app/api/app.py").read_text()


def test_refusals_are_stored_once_and_roll_back() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    policy = ExecutionPolicy()
    cases = (
        ("checkpoint", dict(strategy_watermark=None), "REJECTED", "no_strategy_checkpoint"),
        ("spec", dict(spec_version=494), "REJECTED", "unsupported_spec"),
        ("expired", dict(expires_at=WHEN), "EXPIRED", "stale"),
        ("balance", dict(free_tao_rao=SIZE - 1), "REJECTED", "insufficient_tao"),
        ("subnet", dict(signal_netuid=2), "REJECTED", "subnet_mismatch"),
        ("stale-head", dict(live_head=9), "REJECTED", "beyond_chain_head"),
        ("quote", dict(quote_direction="alpha_to_tao"), "REJECTED", "invalid_quote"),
    )
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            machine = Machine()
            requests = {}
            for key, changes, state, reason in cases:
                request = _request(decision_id=key, **changes)
                requests[key] = request
                step = machine.advance(policy, request, WHEN, OBSERVED)
                assert step.order is not None
                assert step.order.state == state and step.reason == reason
                assert step.order.intent_id is None
            success = _request(decision_id="once")
            requests["once"] = success
            done = machine.advance(policy, success, WHEN, OBSERVED)
            assert done.order is not None and done.order.state == "DRY_RUN_COMPLETE" and done.order.intent_id
            again = machine.advance(policy, success, WHEN, OBSERVED)
            assert again.order is not None and again.order.state == "DRY_RUN_COMPLETE"
            before = len(machine.events)
            with pytest.raises(ConfigError, match="illegal_transition"):
                machine.cancel("once", WHEN)
            assert len(machine.events) == before
            secret = _request(decision_id="secret")
            requests["secret"] = secret
            hidden = machine.advance(policy, secret, WHEN, ObservedCall(hotkey=PHRASE, limit_price_rao=1, allow_partial=False))
            assert hidden.order is not None and hidden.reason == "rejected_secret"
            prepared = prepare(policy, success, OBSERVED)
            assert prepared.call is not None and prepared.call.scale_bytes is None
            save(session, machine, WHEN, requests, {done.order.intent_id: prepared.call})
            assert save(session, machine, WHEN, requests, {done.order.intent_id: prepared.call}) == 0
            assert session.scalar(select(func.count()).select_from(ExecutionEvent).where(ExecutionEvent.state == "DRY_RUN_COMPLETE")) == 1
            for key, _changes, state, reason in cases:
                row = session.get(ExecutionOrder, key)
                assert row is not None and row.state == state and row.reason == reason and row.intent_id is None and row.execution_enabled is False
            assert session.get(ExecutionCall, done.order.intent_id) is not None
            reasons = " ".join(session.scalars(select(ExecutionEvent.reason)).all())
            assert PHRASE not in reasons
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            page = client.get("/btes", params={"order": "once"})
            assert page.status_code == 200
            assert "DRY_RUN_COMPLETE" in page.text and "Not a blockchain transaction" in page.text
            assert PHRASE not in page.text
            assert client.post("/btes").status_code == 405
            restored = load(session)
            assert restored.advance(policy, success, WHEN, OBSERVED).order is not None
            assert save(session, restored, WHEN) == 0
            restored.halt(WHEN)
            assert restored.advance(policy, _request(decision_id="after-halt"), WHEN, OBSERVED).reason == "halted"
            save(session, restored, WHEN)
            assert session.scalar(select(func.count()).select_from(ExecutionOrder).where(ExecutionOrder.order_key == "after-halt")) == 0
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
