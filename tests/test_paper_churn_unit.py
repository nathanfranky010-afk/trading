"""Database-free unit tests for lifecycle-aware re-entry cooldown decisions."""

from types import SimpleNamespace

from app.paper import churn


def test_rebuy_same_block_is_rejected(monkeypatch):
    monkeypatch.setattr(churn, "_lifecycle_still_held", lambda *_: False)
    monkeypatch.setattr(churn, "last_full_exit_block", lambda *_: 10_000)
    signal = SimpleNamespace(action="BUY", lifecycle_id=7401, netuid=74, as_of_block=10_000)

    assert churn.buy_on_cooldown(None, 1, signal) is True


def test_rebuy_275_blocks_after_exit_is_rejected_even_if_another_lifecycle_is_held(monkeypatch):
    # The target lifecycle is flat; a different lifecycle for the same netuid
    # may still be held. That must not disable the netuid-wide cooldown.
    monkeypatch.setattr(churn, "_lifecycle_still_held", lambda _s, _a, lifecycle: lifecycle == 7401)
    monkeypatch.setattr(churn, "last_full_exit_block", lambda *_: 10_000)
    signal = SimpleNamespace(action="BUY", lifecycle_id=7402, netuid=74, as_of_block=10_275)

    assert churn.buy_on_cooldown(None, 1, signal) is True


def test_rebuy_at_cooldown_boundary_is_allowed_for_further_risk_checks(monkeypatch):
    monkeypatch.setattr(churn, "_lifecycle_still_held", lambda *_: False)
    monkeypatch.setattr(churn, "last_full_exit_block", lambda *_: 10_000)
    signal = SimpleNamespace(action="BUY", lifecycle_id=7402, netuid=74, as_of_block=10_900)

    assert churn.buy_on_cooldown(None, 1, signal) is False


def test_scale_in_to_the_same_open_lifecycle_is_not_treated_as_reentry(monkeypatch):
    monkeypatch.setattr(churn, "_lifecycle_still_held", lambda _s, _a, lifecycle: lifecycle == 7401)
    monkeypatch.setattr(
        churn,
        "last_full_exit_block",
        lambda *_: (_ for _ in ()).throw(AssertionError("must not inspect old exits for an open lifecycle")),
    )
    signal = SimpleNamespace(action="BUY", lifecycle_id=7401, netuid=74, as_of_block=10_275)

    assert churn.buy_on_cooldown(None, 1, signal) is False


def test_non_buy_signal_is_not_subject_to_reentry_cooldown(monkeypatch):
    monkeypatch.setattr(
        churn,
        "_lifecycle_still_held",
        lambda *_: (_ for _ in ()).throw(AssertionError("not called for non-BUY")),
    )
    signal = SimpleNamespace(action="SELL", lifecycle_id=7401, netuid=74, as_of_block=10_275)

    assert churn.buy_on_cooldown(None, 1, signal) is False
