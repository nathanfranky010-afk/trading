"""A crashed dry-run write rolls back. An unsupported spec and a halt add no completion."""

import os
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block, SubnetLifecycle
from app.database.models.btps import PaperEntry
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.database.models.btes import ExecutionEvent, ExecutionOrder
from app.execution.lifecycle import Machine
from app.execution.policy import ExecutionPolicy
from app.execution.store import load, save
from app.execution.unsigned import ObservedCall
from app.paper.account import open_account
from app.paper.signal import propose
from app.risk.decision import Policy
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy
from tests.test_btes_policy import SIZE, WHEN, _request

OBSERVED = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_crash_rolls_back_and_a_halt_blocks_the_next_order() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    gate = ExecutionPolicy()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                _paper_spec(session)
                refused = Machine()
                step = refused.advance(gate, _request(decision_id="spec", spec_version=494), WHEN, OBSERVED)
                assert step.order is not None and step.order.state == "REJECTED" and step.reason == "unsupported_spec"
                save(session, refused, WHEN, {"spec": _request(decision_id="spec", spec_version=494)})
                continued = load(session)
                continued.advance(gate, _request(decision_id="crashed"), WHEN, OBSERVED)
                with pytest.raises(RuntimeError, match="crash"):
                    with session.begin_nested():
                        save(session, continued, WHEN, {"crashed": _request(decision_id="crashed")})
                        raise RuntimeError("crash")
                assert session.scalar(select(func.count()).select_from(ExecutionOrder).where(ExecutionOrder.order_key == "crashed")) == 0
                restored = load(session)
                assert save(session, restored, WHEN) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionEvent).where(ExecutionEvent.state == "DRY_RUN_COMPLETE")) == 0
                duplicate = Machine()
                duplicate.advance(gate, _request(decision_id="duplicate"), WHEN, OBSERVED)
                before = session.scalar(select(func.count()).select_from(ExecutionEvent))
                with pytest.raises(ConfigError, match="illegal_transition"):
                    save(session, duplicate, WHEN)
                assert session.scalar(select(func.count()).select_from(ExecutionEvent)) == before
                restored.halt(WHEN)
                assert restored.advance(gate, _request(decision_id="after-halt"), WHEN, OBSERVED).reason == "halted"
                save(session, restored, WHEN)
                assert session.get(ExecutionOrder, "after-halt") is None
                assert session.get(ExecutionOrder, "spec").state == "REJECTED"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btes.execution_orders")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_entries")).scalar_one() == 0
    finally:
        engine.dispose()


def _paper_spec(session: Session) -> None:
    minimum = session.scalar(select(func.min(Block.block_number)))
    assert minimum is not None and minimum > 1
    block_number = minimum - 1
    session.add(Block(block_number=block_number, block_hash="m10-spec-496", block_time=WHEN, spec_version=496, source="backfill"))
    lifecycle = session.scalars(select(SubnetLifecycle).order_by(SubnetLifecycle.id).limit(1)).first()
    assert lifecycle is not None
    session.add(Strategy(id="m10_recovery", name="probe", status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id="m10_recovery", version="0", code_hash="probe", config_hash="probe", created_at=WHEN)
    session.add(version)
    session.flush()
    approve_strategy(session, version.id, "research-operator", "fixture coverage", WHEN)
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, status="completed")
    session.add(run)
    session.flush()
    session.add(
        StrategySignal(
            signal_id="m10-spec",
            run_id=run.id,
            version_id=version.id,
            lifecycle_id=lifecycle.id,
            netuid=lifecycle.netuid,
            action="BUY",
            signal_score=None,
            score_is_probability=False,
            as_of_block=block_number,
            as_of=WHEN,
            expires_at=WHEN + timedelta(minutes=5),
            reference_price_rao=5_000_000,
            entry_quote_rao=None,
            data_quality="fixture",
            validation_status="VALIDATED",
            execution_enabled=False,
            input_version="m10-spec",
        )
    )
    session.flush()
    watermark = session.get(StrategyCheckpoint, CONSUMER)
    assert watermark is not None and block_number <= watermark.watermark_block
    account = open_account(session, "m10-recovery", 100 * SIZE, WHEN)
    proposal = propose(session, Policy(), account.account_id, "m10-spec", WHEN, SIZE, None)
    assert proposal.reason == "unsupported_spec"
    assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.kind == "buy")) == 0
