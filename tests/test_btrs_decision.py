"""BTRS decisions stay in memory. A missing input rejects, and execution stays off."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.risk.decision import Policy, RiskRequest, evaluate

WHEN = datetime(2026, 11, 22, tzinfo=timezone.utc)
TAO = 1_000_000_000
EQUITY = 100 * TAO


def _request(**changes) -> RiskRequest:
    values = dict(
        signal_id="sig",
        signal_block=10,
        expires_at=WHEN + timedelta(minutes=5),
        evaluated_at=WHEN,
        strategy="buy_and_hold",
        strategy_version="0",
        lifecycle_id=2,
        netuid=1,
        block_number=10,
        spec_version=493,
        action="BUY",
        requested_rao=10 * TAO,
        equity_rao=EQUITY,
        cash_rao=EQUITY,
        held_alpha_rao=None,
        spot_rao=5_000_000,
        reserve_tao_rao=20_000 * TAO,
        quote_size_rao=10 * TAO,
        quote_output_rao=1_000,
        quote_slippage_rao=0,
        spot_block=10,
        peak_equity_rao=EQUITY,
        regime="sideways",
        correlation=Decimal("0"),
        correlation_observations=30,
        returns=(Decimal("0.01"), Decimal("-0.01")),
        whale_count=0,
        execution_enabled=False,
    )
    values.update(changes)
    return RiskRequest(**values)


def _policy(**changes) -> Policy:
    values = dict(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
    values.update(changes)
    return Policy(**values)


def test_the_same_request_keeps_one_id_and_cannot_execute() -> None:
    policy = _policy()
    first = evaluate(policy, _request())
    second = evaluate(policy, _request())
    assert first.decision_id == second.decision_id
    assert first.verdict == "APPROVE"
    assert first.permitted_rao == 10 * TAO
    assert first.execution_enabled is False
    assert first.policy_version == "btrs-policy-v2"
    blocked = evaluate(policy, _request(execution_enabled=True))
    assert blocked.verdict == "REJECT"
    assert blocked.reason == "execution_disabled"
    assert blocked.execution_enabled is False


def test_missing_inputs_reject_before_a_size_is_chosen() -> None:
    policy = _policy()
    assert evaluate(policy, _request(signal_id=None)).reason == "missing_signal"
    assert evaluate(policy, _request(signal_block=11)).reason == "signal_off_block"
    assert evaluate(policy, _request(expires_at=None)).reason == "missing_expiry"
    assert evaluate(policy, _request(evaluated_at=WHEN + timedelta(minutes=5))).reason == "stale"
    assert evaluate(policy, _request(requested_rao=None)).reason == "missing_size"
    assert evaluate(policy, _request(requested_rao=0)).reason == "missing_size"
    assert evaluate(policy, _request(spec_version=496)).reason == "unsupported_spec"
    assert evaluate(policy, _request(spec_version=494)).verdict == "APPROVE"
    assert evaluate(policy, _request(cash_rao=None)).reason == "missing_cash"
    assert evaluate(policy, _request(reserve_tao_rao=None)).reason == "missing_liquidity"
    assert evaluate(policy, _request(quote_size_rao=None)).reason == "no_quote"
    assert evaluate(Policy(), _request()).reason == "risk_budget_not_configured"


def test_cash_and_reserve_are_hard_rejects() -> None:
    policy = _policy()
    assert evaluate(policy, _request(requested_rao=EQUITY + 1)).reason == "insufficient_tao"
    assert evaluate(policy, _request(reserve_tao_rao=10 * TAO - 1)).reason == "insufficient_liquidity"


def test_the_risk_budget_floors_and_a_zero_size_rejects() -> None:
    # 100 TAO * 0.01 / 0.03 = 33.333... TAO, floored to rao.
    policy = _policy(stop_distance=Decimal("0.03"))
    reduced = evaluate(policy, _request(requested_rao=50 * TAO, quote_size_rao=50 * TAO))
    assert reduced.verdict == "REJECT"
    assert reduced.reason == "quote_mismatch"
    sized = evaluate(policy, _request(requested_rao=50 * TAO, quote_size_rao=20 * TAO))
    budget = int((Decimal(EQUITY) * Decimal("0.01") / Decimal("0.03")).to_integral_value())
    assert sized.verdict == "REDUCE"
    assert sized.reason == "quote_capacity"
    assert sized.permitted_rao == 20 * TAO
    assert sized.permitted_rao < budget
    exact = evaluate(policy, _request(requested_rao=budget, quote_size_rao=budget))
    assert exact.verdict == "APPROVE"
    assert exact.permitted_rao == budget
    half = evaluate(
        _policy(risk_budget=Decimal(1), stop_distance=Decimal(2)),
        _request(equity_rao=3, cash_rao=3, requested_rao=2, quote_size_rao=2, reserve_tao_rao=3),
    )
    assert half.verdict == "REJECT"
    assert half.reason == "quote_mismatch"
    tiny = evaluate(_policy(), _request(equity_rao=1, cash_rao=1, requested_rao=1, quote_size_rao=1, reserve_tao_rao=1))
    assert tiny.reason == "zero_size"
    assert evaluate(_policy(risk_budget=Decimal("0")), _request()).reason == "risk_budget_not_configured"


def test_a_missing_market_observation_rejects_the_buy() -> None:
    policy = _policy()
    assert evaluate(policy, _request(regime=None)).reason == "missing_regime"
    assert evaluate(policy, _request(regime="ambiguous")).reason == "missing_regime"
    assert evaluate(policy, _request(correlation=None)).reason == "missing_correlation"
    assert evaluate(policy, _request(correlation_observations=29)).reason == "missing_correlation"
    assert evaluate(policy, _request(returns=(Decimal("0.01"),))).reason == "missing_volatility"
    assert evaluate(policy, _request(spot_block=4)).reason == "stale_mark"
    assert evaluate(policy, _request(quote_slippage_rao=None)).reason == "missing_impact"
    halted = evaluate(policy, _request(peak_equity_rao=EQUITY + 1))
    assert evaluate(_policy(max_drawdown_rao=1), _request(peak_equity_rao=EQUITY + 1)).reason == "drawdown_halt"
    assert halted.verdict == "APPROVE"
    flagged = evaluate(policy, _request(whale_count=None))
    assert flagged.verdict == "APPROVE"
    assert flagged.reasons == ("approved", "whale_not_evaluated")
    assert evaluate(policy, _request(whale_count=2)).reasons == ("approved", "whale_observed")


def test_a_sell_needs_a_mark_a_position_and_the_same_quote_size() -> None:
    policy = _policy()
    held = 150 * TAO
    price = 5_000_000
    full = evaluate(policy, _request(action="SELL", requested_rao=TAO, held_alpha_rao=held, quote_size_rao=held, spot_rao=price))
    assert full.verdict == "APPROVE"
    assert full.permitted_rao == held
    assert evaluate(policy, _request(action="SELL", requested_rao=TAO, held_alpha_rao=held, quote_size_rao=held, spot_rao=None)).reason == "missing_mark"
    assert evaluate(policy, _request(action="SELL", requested_rao=TAO, held_alpha_rao=None, quote_size_rao=held)).reason == "missing_position"
    assert evaluate(policy, _request(action="SELL", requested_rao=TAO, held_alpha_rao=0, quote_size_rao=held)).reason == "insufficient_alpha"
    assert evaluate(policy, _request(action="SELL", requested_rao=TAO, held_alpha_rao=held, quote_size_rao=held - 1, spot_rao=price)).reason == "quote_mismatch"
    reduce_alpha = (TAO * TAO) // price
    reduced = evaluate(
        policy,
        _request(
            action="REDUCE",
            requested_rao=TAO,
            held_alpha_rao=500 * TAO,
            quote_size_rao=reduce_alpha,
            spot_rao=price,
        ),
    )
    assert reduced.verdict == "APPROVE"
    assert reduced.permitted_rao == reduce_alpha
    assert reduced.permitted_rao < 500 * TAO
    capped = evaluate(
        policy,
        _request(action="REDUCE", requested_rao=TAO, held_alpha_rao=reduce_alpha // 2, quote_size_rao=reduce_alpha // 2, spot_rao=price),
    )
    assert capped.permitted_rao == reduce_alpha // 2
    assert evaluate(policy, _request(action="REDUCE", requested_rao=1, held_alpha_rao=held, quote_size_rao=1, spot_rao=2 * TAO)).reason == "insufficient_alpha"
