"""Stored signal states. The classifier does not invent a reason."""

from app.api.btss_states import classify


def test_a_directional_action_is_a_research_signal() -> None:
    assert classify("HOLD", "hold_tao") == "research_signal"
    assert classify("BUY", "buy_and_hold") == "research_signal"


def test_no_signal_is_a_pass_with_no_opportunity() -> None:
    assert classify("NO_SIGNAL", "inside") == "no_opportunity"
    assert classify("NO_SIGNAL", None) == "no_opportunity"


def test_a_missing_close_is_insufficient_history() -> None:
    assert classify("BLOCKED", "missing:close") == "insufficient_history"
    assert classify("BLOCKED", "short_history") == "insufficient_history"


def test_a_missing_regime_or_flow_is_a_missing_dependency() -> None:
    assert classify("BLOCKED", "regime") == "missing_dependency"
    assert classify("BLOCKED", "missing:15m") == "missing_dependency"
    assert classify("BLOCKED", "reconcile") == "missing_dependency"


def test_the_data_gate_is_an_unapproved_method() -> None:
    assert classify("BLOCKED", "data_gate") == "unapproved"


def test_a_stale_reason_stays_stale() -> None:
    assert classify("BLOCKED", "stale") == "stale"
