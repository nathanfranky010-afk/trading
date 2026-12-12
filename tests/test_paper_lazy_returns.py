"""Volatility is loaded only after the earlier buy gates, and the series is unchanged."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from types import SimpleNamespace

from app.paper.features import returns_from_spots
from app.paper.signal import propose
from app.risk.decision import Policy, RiskRequest, evaluate

WHEN = datetime(2026, 11, 22, tzinfo=timezone.utc)
TAO = 1_000_000_000
EQUITY = 100 * TAO
SERIES = (Decimal("0.01"), Decimal("-0.01"))


def _request(**changes) -> RiskRequest:
    values = dict(
        signal_id="sig",
        signal_block=10,
        expires_at=WHEN + timedelta(minutes=5),
        evaluated_at=WHEN,
        strategy="momentum",
        strategy_version="0",
        lifecycle_id=2,
        netuid=1,
        block_number=10,
        spec_version=493,
        action="BUY",
        requested_rao=TAO,
        equity_rao=EQUITY,
        cash_rao=EQUITY,
        held_alpha_rao=None,
        spot_rao=5_000_000,
        reserve_tao_rao=20_000 * TAO,
        quote_size_rao=TAO,
        quote_output_rao=1_000,
        quote_slippage_rao=0,
        spot_block=10,
        peak_equity_rao=EQUITY,
        regime="sideways",
        correlation=Decimal("0"),
        correlation_observations=30,
        returns=None,
        whale_count=0,
        execution_enabled=False,
    )
    values.update(changes)
    return RiskRequest(**values)


def _policy() -> Policy:
    return Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))


def test_returns_are_not_loaded_before_quote_correlation_or_for_a_sell() -> None:
    calls = []

    def provider():
        calls.append("load")
        return SERIES

    policy = _policy()
    assert evaluate(policy, _request(quote_size_rao=None, returns_provider=provider)).reason == "no_quote"
    assert evaluate(policy, _request(correlation=None, returns_provider=provider)).reason == "missing_correlation"
    assert evaluate(policy, _request(action="HOLD", returns_provider=provider)).reason == "unsupported_action"
    assert (
        evaluate(
            policy,
            _request(
                action="SELL",
                held_alpha_rao=2_000,
                requested_rao=1_000,
                quote_size_rao=2_000,
                quote_output_rao=500,
                returns_provider=provider,
            ),
        ).reason
        == "approved"
    )
    assert calls == []
    lazy = evaluate(policy, _request(returns_provider=provider))
    direct = evaluate(policy, _request(returns=SERIES))
    assert calls == ["load"]
    assert lazy.reason == direct.reason
    assert lazy.verdict == direct.verdict
    assert lazy.decision_id == direct.decision_id
    assert lazy.execution_enabled is False


def test_an_unvalidated_signal_does_not_load_returns(monkeypatch) -> None:
    calls = []

    def provider():
        calls.append("load")
        return SERIES

    monkeypatch.setattr("app.paper.signal.snapshot", lambda *args, **kwargs: SimpleNamespace(account_id=1))
    monkeypatch.setattr("app.paper.signal._persist", lambda *args, **kwargs: args[5])
    monkeypatch.setattr("app.paper.signal.lock_account_for_posting", lambda *_: SimpleNamespace(mode="REALTIME_PAPER"))
    monkeypatch.setattr("app.paper.signal._previous_sized_buy", lambda *_: None)
    signal = SimpleNamespace(
        signal_id="s",
        validation_status="UNVALIDATED",
        action="BUY",
        lifecycle_id=1,
        as_of_block=10,
        netuid=1,
        version_id=1,
        as_of=WHEN,
        reference_price_rao=None,
        expires_at=None,
        execution_enabled=False,
    )

    class Session:
        def get(self, model, key, *, with_for_update=False):
            return signal if key == "s" else None

        def scalar(self, _statement):
            return None

    result = propose(Session(), _policy(), 1, "s", WHEN, TAO, None, returns_provider=provider)  # type: ignore[arg-type]
    assert result.reason == "unvalidated"
    assert result.execution_enabled is False
    assert calls == []


def test_narrow_spot_pairs_match_the_full_history_returns() -> None:
    pairs = [(1, 100), (2, 110), (3, 121)]
    assert returns_from_spots(pairs) == (Decimal("0.1"), Decimal("0.1"))
    assert returns_from_spots([(1, 100), (2, 110), (4, 121), (5, 0)]) == (
        Decimal("0.1"),
        (Decimal(0) - Decimal(121)) / Decimal(121),
    )
    assert returns_from_spots([(1, 100), (3, 110)]) is None
    assert returns_from_spots([(1, 100)]) is None
