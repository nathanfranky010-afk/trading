"""Dry-run orders change state only along the allowed path. A halt stays set."""

from datetime import timedelta
from threading import Thread

import pytest

from app.core.errors import ConfigError
from app.execution.lifecycle import Machine
from app.execution.policy import ExecutionPolicy
from app.execution.unsigned import ObservedCall
from tests.test_btes_policy import WHEN, _request

OBSERVED = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)


def test_one_completion_survives_a_restart_and_a_second_pass() -> None:
    policy = ExecutionPolicy()
    machine = Machine()
    first = machine.advance(policy, _request(), WHEN, OBSERVED)
    assert first.order is not None
    assert first.order.state == "DRY_RUN_COMPLETE"
    assert first.order.retry == "no_retry"
    assert first.order.execution_enabled is False
    assert first.order.intent_id
    again = machine.advance(policy, _request(), WHEN, OBSERVED)
    assert again.order is not None and again.order.state == "DRY_RUN_COMPLETE"
    completions = [event for event in machine.events if event.state == "DRY_RUN_COMPLETE"]
    assert len(completions) == 1
    restored = Machine.restore(machine.events)
    assert restored.halted is False
    restored.advance(policy, _request(), WHEN, OBSERVED)
    assert len([event for event in restored.events if event.state == "DRY_RUN_COMPLETE"]) == 1
    refused = machine.advance(policy, _request(verdict="REJECT", decision_id="other"), WHEN, OBSERVED)
    assert refused.order is not None and refused.order.state == "REJECTED" and refused.order.intent_id is None
    assert refused.retry == "no_retry"


def test_a_missing_argument_waits_and_a_deadline_expires() -> None:
    policy = ExecutionPolicy()
    machine = Machine()
    waiting = machine.advance(policy, _request(), WHEN, ObservedCall())
    assert waiting.order is not None
    assert waiting.order.state == "VALIDATED"
    assert waiting.reason == "missing_call_argument"
    assert waiting.retry == "needs_input"
    done = machine.advance(policy, _request(), WHEN, OBSERVED)
    assert done.order is not None and done.order.state == "DRY_RUN_COMPLETE"
    assert len([event for event in machine.events if event.state == "DRY_RUN_COMPLETE"]) == 1
    expired = Machine().advance(policy, _request(expires_at=WHEN), WHEN, OBSERVED)
    assert expired.order is not None and expired.order.state == "EXPIRED" and expired.reason == "stale"
    open_order = Machine()
    assert open_order.advance(policy, _request(), WHEN, ObservedCall()).order is not None
    later = open_order.advance(policy, _request(), WHEN + timedelta(minutes=5), OBSERVED)
    assert later.order is not None and later.order.state == "EXPIRED"


def test_halt_is_sticky_and_cancel_follows_the_transitions() -> None:
    policy = ExecutionPolicy()
    machine = Machine()
    machine.halt(WHEN)
    held = machine.advance(policy, _request(), WHEN, OBSERVED)
    assert held.order is None and held.reason == "halted" and held.retry == "halted"
    assert machine.events[-1].state == "HALTED"
    with pytest.raises(ConfigError, match="halted"):
        machine.resume()
    assert machine.halted is True
    machine.halt(WHEN)
    assert len([event for event in machine.events if event.state == "HALTED"]) == 1
    running = Machine()
    started = running.advance(policy, _request(), WHEN, ObservedCall())
    assert started.order is not None
    running.halt(WHEN)
    paused = running.advance(policy, _request(), WHEN, OBSERVED)
    assert paused.reason == "halted" and paused.order is not None and paused.order.state == "VALIDATED"
    cancelled = Machine()
    opened = cancelled.advance(policy, _request(), WHEN, ObservedCall())
    assert opened.order is not None
    step = cancelled.cancel(opened.order.order_key, WHEN)
    assert step.order is not None and step.order.state == "CANCELLED"
    with pytest.raises(ConfigError, match="illegal_transition"):
        cancelled.cancel(opened.order.order_key, WHEN)
    assert cancelled.events[-1].state == "CANCELLED"


def test_two_passes_at_once_complete_once() -> None:
    policy = ExecutionPolicy()
    machine = Machine()
    errors: list[BaseException] = []

    def _run() -> None:
        try:
            machine.advance(policy, _request(), WHEN, OBSERVED)
        except BaseException as exc:
            errors.append(exc)

    first = Thread(target=_run)
    second = Thread(target=_run)
    first.start()
    second.start()
    first.join()
    second.join()
    assert errors == []
    assert len([event for event in machine.events if event.state == "DRY_RUN_COMPLETE"]) == 1
