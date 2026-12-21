"""Quote newly validated paper buys in the same follow pass, behind an off-by-default flag."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import QuoteRequest
from app.config.loader import load_config, project_root
from app.core.errors import ConfigError
from app.database.models import Block, SubnetPoolSnapshot
from app.database.models.btps import PaperAccount, PaperWorker
from app.database.models.btss import SignalHistory, StrategyRun, StrategySignal, StrategyVersion
from app.paper import pricing
from app.paper.policy_validate import apply_new_signal_policy, set_auto_validation
from app.paper.worker import WorkerPass
from app.workers.paper import _follow_pass, _quote_plan, _running_pass, follow_loop
from tests.test_paper_capital_postgres import BLOCK, TAO, WHEN, _account, _seed, _test_store
from tests.test_paper_exit_gates import _checkpoint, _signal
from tests.test_paper_forward_pricing import at, receipt, request

MISSING = Path("/tmp/btis-no-such-env-file")


def _settings(*, enabled: bool):
    return SimpleNamespace(
        paper=SimpleNamespace(
            quote_after_validate=enabled,
            follow=SimpleNamespace(max_lag_blocks=150, skip_ahead=True),
            quotes=SimpleNamespace(concurrency=8),
            risk=SimpleNamespace(max_open_positions=8, allow_scale_in=False, policy_version="btrs-paper-policy-v1"),
        )
    )


def test_quote_after_validate_defaults_off_and_reads_the_environment() -> None:
    settings = load_config(project_root() / "config" / "base.yaml", require_database=False, environ={}, env_file=MISSING)
    assert settings.paper.quote_after_validate is False
    enabled = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_PAPER_QUOTE_AFTER_VALIDATE": "true"},
        env_file=MISSING,
    )
    assert enabled.paper.quote_after_validate is True
    disabled = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_PAPER_QUOTE_AFTER_VALIDATE": "false"},
        env_file=MISSING,
    )
    assert disabled.paper.quote_after_validate is False
    with pytest.raises(ConfigError, match="BTIS_PAPER_QUOTE_AFTER_VALIDATE"):
        load_config(
            project_root() / "config" / "base.yaml",
            require_database=False,
            environ={"BTIS_PAPER_QUOTE_AFTER_VALIDATE": "maybe"},
            env_file=MISSING,
        )


def test_follow_loop_still_prepares_before_once() -> None:
    order = []
    state = {"passes": 0}

    def prepare() -> None:
        order.append("prepare")

    def once() -> None:
        order.append("once")
        state["passes"] += 1

    assert follow_loop(
        once=once,
        prepare=prepare,
        status=lambda: "running",
        sleep=lambda _seconds: None,
        stop=lambda: state["passes"] >= 1,
        interval=12,
    ) == 0
    assert order == ["prepare", "once"]


def test_flag_off_keeps_one_follow_transaction_and_does_not_quote_after_validation(monkeypatch) -> None:
    order = []

    def transact(_engine, operation):
        order.append(("tx", operation.__defaults__))
        processed = 1 if len([item for item in order if item[0] == "tx"]) < 2 else 0
        return WorkerPass("running", processed, None, len(order), "s", False)

    monkeypatch.setattr("app.workers.paper.paper_transaction", transact)
    monkeypatch.setattr("app.workers.paper._prepare", lambda *args, **kwargs: order.append("prepare"))
    _running_pass(object(), 1, _settings(enabled=False), 10)
    assert "prepare" not in order
    assert [item[1] for item in order if item[0] == "tx"] == [(True,), (False,)]


def test_flag_on_validates_then_quotes_then_catches_up(monkeypatch) -> None:
    order = []

    def follow_pass(session, account_id, settings, limit, *, prepare=True, pages=1, execute=True):
        order.append(("follow", prepare, execute))
        return WorkerPass("running", 0, None, 1, "s", False)

    def transact(_engine, operation):
        return operation(object())

    monkeypatch.setattr("app.workers.paper._follow_pass", follow_pass)
    monkeypatch.setattr("app.workers.paper.paper_transaction", transact)
    monkeypatch.setattr("app.workers.paper._prepare", lambda *args, **kwargs: order.append("prepare"))
    _running_pass(object(), 1, _settings(enabled=True), 10)
    assert order[0] == ("follow", True, False)
    assert order[1] == "prepare"
    assert order[2] == ("follow", False, True)


def test_flag_on_quote_failure_does_not_skip_catch_up_or_raise(monkeypatch) -> None:
    order = []

    def follow_pass(session, account_id, settings, limit, *, prepare=True, pages=1, execute=True):
        order.append(("follow", prepare, execute))
        return WorkerPass("running", 0 if not execute else 0, None, 1, "s", False)

    def transact(_engine, operation):
        return operation(object())

    def boom(*_args, **_kwargs):
        order.append("prepare")
        raise RuntimeError("quote plan failed")

    monkeypatch.setattr("app.workers.paper._follow_pass", follow_pass)
    monkeypatch.setattr("app.workers.paper.paper_transaction", transact)
    monkeypatch.setattr("app.workers.paper._prepare", boom)
    _running_pass(object(), 1, _settings(enabled=True), 10)
    assert order == [("follow", True, False), "prepare", ("follow", False, True)]


def test_flag_on_policy_failure_does_not_quote_or_catch_up(monkeypatch) -> None:
    order = []

    def transact(_engine, operation):
        order.append("tx")
        return None

    monkeypatch.setattr("app.workers.paper.paper_transaction", transact)
    monkeypatch.setattr("app.workers.paper._prepare", lambda *args, **kwargs: order.append("prepare"))
    _running_pass(object(), 1, _settings(enabled=True), 10)
    assert order == ["tx"]


@pytest.fixture
def pending_buy(monkeypatch):
    pricing.clear_execution_waits()
    now = [at(37)]
    monkeypatch.setattr(pricing, "utc_now", lambda: now[0])
    monkeypatch.setenv("BTIS_PAPER_MIN_HOLD_BLOCKS", "0")
    with _test_store() as engine, Session(engine) as session:
        target, _ = _seed(session, ids=())
        account_id = _account(session)
        version = session.scalar(select(StrategyVersion))
        session.scalar(select(StrategyRun)).evaluated_at = at(15)
        signal = _signal(session, version, target.id, "quote-after-buy", "BUY", WHEN, BLOCK, TAO)
        parent = session.get(Block, BLOCK)
        for step in range(1, 7):
            header = Block(
                block_number=BLOCK + step,
                block_hash=f"quote-after-{step}",
                parent_hash=parent.block_hash,
                block_time=at(step * 12),
                spec_version=493,
                source="live",
            )
            session.add(header)
            session.add(
                SubnetPoolSnapshot(
                    block_number=header.block_number,
                    lifecycle_id=target.id,
                    tao_reserve_rao=1000 * TAO,
                    alpha_reserve_rao=1000 * TAO,
                    spot_price_rao=TAO,
                )
            )
            parent = header
        _checkpoint(session, BLOCK + 6)
        set_auto_validation(session, account_id, True, 24, 50, WHEN - timedelta(hours=1))
        session.commit()
        yield engine, session, session.get(PaperAccount, account_id), target, signal, now


def test_unvalidated_buy_is_not_quoted_and_a_new_session_misses_an_uncommitted_validation(pending_buy) -> None:
    engine, session, account, _life, signal, _now = pending_buy
    config = load_config(require_database=False, environ={}, env_file=MISSING)
    assert signal.validation_status == "UNVALIDATED"
    assert _quote_plan(session, account, config) == []
    stored = apply_new_signal_policy(session, account.id, at(25), watermark=BLOCK + 6, max_lag_blocks=150)
    assert stored == 1
    session.flush()
    with Session(engine) as other:
        unseen = other.get(StrategySignal, signal.signal_id)
        assert unseen is not None and unseen.validation_status == "UNVALIDATED"
        assert _quote_plan(other, other.get(PaperAccount, account.id), config) == []
    session.commit()
    with Session(engine) as visible:
        planned = _quote_plan(visible, visible.get(PaperAccount, account.id), config)
        assert planned
        assert all(item.block_number != BLOCK for item in planned)


def test_quote_plan_after_validation_uses_the_first_post_decision_block(pending_buy) -> None:
    _engine, session, account, life, signal, now = pending_buy
    config = load_config(require_database=False, environ={}, env_file=MISSING)
    stored = apply_new_signal_policy(session, account.id, at(25), watermark=BLOCK + 6, max_lag_blocks=150)
    assert stored == 1
    session.commit()
    session.refresh(signal)
    ready = session.scalar(
        select(SignalHistory.effective_at).where(
            SignalHistory.signal_id == signal.signal_id,
            SignalHistory.state == "ACTIVE",
        )
    )
    assert ready == at(25)
    now[0] = at(26)
    assert _quote_plan(session, account, config) == []
    now[0] = at(37)
    planned = _quote_plan(session, account, config)
    expected = request(life, 3)
    assert planned == [expected]
    header = session.get(Block, expected.block_number)
    assert header is not None
    assert header.block_time >= ready
    assert header.block_number > signal.as_of_block
    assert signal.as_of_block == BLOCK
    assert signal.execution_enabled is False
    worker = session.get(PaperWorker, account.id)
    assert worker is not None and worker.execution_enabled is False


def test_already_stored_quote_is_not_planned_again(pending_buy) -> None:
    _engine, session, account, life, signal, now = pending_buy
    config = load_config(require_database=False, environ={}, env_file=MISSING)
    apply_new_signal_policy(session, account.id, at(25), watermark=BLOCK + 6, max_lag_blocks=150)
    session.commit()
    now[0] = at(37)
    planned = _quote_plan(session, account, config)
    assert planned == [request(life, 3)]
    receipt(session, planned[0], 2 * TAO, now[0])
    session.commit()
    assert _quote_plan(session, account, config) == []
    assert signal.execution_enabled is False


def test_missing_post_decision_block_does_not_quote_the_signal_block(pending_buy) -> None:
    _engine, session, account, life, signal, now = pending_buy
    config = load_config(require_database=False, environ={}, env_file=MISSING)
    apply_new_signal_policy(session, account.id, at(80), watermark=BLOCK + 6, max_lag_blocks=150)
    session.commit()
    now[0] = at(85)
    planned = _quote_plan(session, account, config)
    assert planned == []
    source = QuoteRequest(life.id, life.netuid, BLOCK, "tao_to_alpha", TAO)
    assert source not in planned
    assert signal.as_of_block == BLOCK
    head = session.get(Block, BLOCK + 6)
    assert head is not None and head.block_time < at(80)


def test_follow_pass_without_execute_validates_and_leaves_the_fill_for_later(pending_buy) -> None:
    _engine, session, account, _life, signal, _now = pending_buy
    settings = load_config(require_database=False, environ={}, env_file=MISSING)
    result = _follow_pass(session, account.id, settings, 10, prepare=True, pages=1, execute=False)
    session.commit()
    session.refresh(signal)
    assert result is not None and result.processed == 0
    assert signal.validation_status == "VALIDATED"
    assert signal.execution_enabled is False
