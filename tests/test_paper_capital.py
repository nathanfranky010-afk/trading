"""The approved paper-capital contract, expressed in whole TAO rao."""

from dataclasses import replace
from decimal import Decimal as D, localcontext
from types import SimpleNamespace

import pytest

from app.api import layout
from app.analytics.liquidity import usable_output
from app.core.errors import ConfigError
from app.paper.policy import PaperRiskLimits, apply_policy, stored_policy
from app.paper.settings import parse_settings_form
from app.risk.capital import CapitalLimits, purchase_plan
from app.risk.decision import Policy, _budget_rao
from app.database.models.base import whole_rao

TAO = 10**9
LIMITS = CapitalLimits(
    reserve_fraction=D("0.10"), purchase_fraction=D("0.01"), max_subnet_share=D("1"),
    max_total_share=D("1"), max_correlated_share=D("1"), max_pool_share=D("0.5"),
    max_price_impact=D("0.02"), max_drawdown_fraction=D("0.5"), max_positions=4,
    allow_scale_in=True, valuation="spot",
)
# Explicit fixture inputs; neither is a product default.
POLICY = Policy(capital=LIMITS, risk_budget=D("0.05"), stop_distance=D("0.05"))


def test_an_unsaved_worker_buys_two_percent_not_one_tao() -> None:
    from app.paper.policy import service_policy, with_conservative_capital
    from app.risk.capital import purchase_plan

    policy = with_conservative_capital(Policy())
    assert policy.capital.purchase_fraction == D("0.02")
    assert policy.capital.reserve_fraction == D("0.50")
    assert policy.risk_budget == D("0.005")
    plan = purchase_plan(
        policy.capital, initial_rao=100 * TAO, cash_rao=100 * TAO, reserved_rao=0, values={},
        pending={}, correlations={}, lifecycle_id=1, pool_rao=10_000 * TAO, peak_rao=100 * TAO,
        risk=policy.risk_budget, stop=policy.stop_distance,
    )
    assert plan.size_rao == 2 * TAO
    row = SimpleNamespace(
        capital_policy=None, enforce_reserve=True, require_expiry=True, require_quote=True,
        require_regime=True, require_correlation=True, require_volatility=True, require_drawdown=True,
        max_spot_age_blocks=5, max_drawdown_rao=None, risk_budget=None, stop_distance=None,
        max_open_positions=None, allow_scale_in=None, policy_version=None,
    )
    assert service_policy(row).capital.purchase_fraction == D("0.02")


def sized(limits=LIMITS, **overrides):
    inputs = dict(initial_rao=120 * TAO, cash_rao=120 * TAO, reserved_rao=0, values={},
                  pending={}, correlations={}, lifecycle_id=1, pool_rao=1000 * TAO,
                  peak_rao=120 * TAO, risk=POLICY.risk_budget, stop=POLICY.stop_distance)
    return purchase_plan(limits, **{**inputs, **overrides})


def form(**values):
    return {
        "name": "paper-capital", "opening_tao": "120", "order_size_tao": "1",
        "mode": "REALTIME_PAPER", "run_id": "capital-run", "sizing_mode": "percentage",
        **{k: str(v) for k, v in LIMITS.document().items()}, "allow_scale_in": "on",
        "risk_budget": "0.05", "stop_distance": "0.05", "approve_capital_risk": "on", **values,
    }


def test_initial_reserve_and_dynamic_equity_are_independent():
    first = sized()
    lower = sized(cash_rao=60*TAO, values={1: 20*TAO})
    assert first.inputs["protected_floor_rao"] == lower.inputs["protected_floor_rao"] == 12*TAO
    assert (first.size_rao, lower.size_rao) == (1_200_000_000, 800_000_000)
    assert lower.inputs["risk_budget_rao"] == 4*TAO


def test_at_or_below_reserve_is_not_an_executable_buy():
    boundary = replace(LIMITS, purchase_fraction=D("0.90"))
    assert sized(boundary).reason == "protected_reserve"
    assert sized(replace(boundary, purchase_fraction=D("1"))).reason == "protected_reserve"
    for cash in (12*TAO, 12*TAO-1):
        assert sized(cash_rao=cash).reason == "protected_reserve"
    # A depth cap one rao below the boundary admits a genuinely smaller order.
    plan = sized(boundary, pool_rao=(108*TAO-1)*2)
    assert plan.size_rao == 108*TAO-1 and plan.binding == "depth_cap"
    # The mathematical reserve is 12.1 rao, not 12 or 13; leaving 13 is valid.
    assert sized(replace(LIMITS, purchase_fraction=D(1)), initial_rao=121, cash_rao=121, peak_rao=121).size_rao == 108


def test_missing_values_never_default_to_zero_and_pending_buys_are_not_losses():
    assert sized(values={2: None}).reason == "missing_equity"
    assert sized(risk=None, stop=None).reason == "risk_budget_not_configured"
    assert sized(reserved_rao=10).reason == "unattributed_reservation"
    plan = sized(reserved_rao=107*TAO, pending={1: 107*TAO})
    assert plan.reason == "protected_reserve"
    assert plan.inputs["equity_rao"] == 120*TAO
    assert plan.inputs["available_rao"] == 13*TAO


def test_exposure_caps_count_existing_positions_and_pending_orders():
    base = replace(LIMITS, purchase_fraction=D("0.50"))
    plan = sized(replace(base, max_subnet_share=D("0.20")), cash_rao=100*TAO,
                 values={1: 20*TAO}, pending={1: 2*TAO}, reserved_rao=2*TAO)
    assert (plan.binding, plan.size_rao) == ("subnet_cap", 2*TAO)
    plan = sized(replace(base, max_total_share=D("0.25")), cash_rao=100*TAO, values={2: 20*TAO}, correlations={2: D(0)})
    assert (plan.binding, plan.size_rao) == ("exposure_cap", 10*TAO)
    assert sized(replace(base, max_positions=1), reserved_rao=TAO, pending={2: TAO}).reason == "position_limit"
    assert sized(replace(base, allow_scale_in=False), values={1: TAO}).reason == "position_limit"


def test_correlation_uses_the_target_and_never_gives_credit_for_negative_correlation():
    cap = replace(LIMITS, purchase_fraction=D("0.6"), max_correlated_share=D("0.25"))
    exposures = dict(cash_rao=90*TAO, values={1: 10*TAO, 2: 20*TAO})
    positive = sized(cap, correlations={2: D("0.75")}, **exposures)
    negative = sized(cap, correlations={2: D("-0.75")}, **exposures)
    assert (positive.binding, positive.size_rao) == ("correlated_cap", 5*TAO)
    assert negative.size_rao == 20*TAO
    assert sized(cap, **exposures).reason == "missing_portfolio_correlation"
    assert sized(cap, correlations={2: D("NaN")}, **exposures).reason == "missing_portfolio_correlation"


def test_separate_risk_budget_drawdown_and_single_rao_rounding():
    assert sized(risk=D("0.0001"), stop=D("0.05")).size_rao == 240_000_000
    assert sized(cash_rao=60*TAO).reason == "drawdown_halt"
    huge = 10**68 + 999
    plan = sized(cash_rao=huge, initial_rao=huge, pool_rao=huge*2, peak_rao=huge, risk=D("0.00017"), stop=D("0.03"))
    assert plan.size_rao == huge * 17 // 3000
    assert plan.target_rao == huge // 100
    assert sized(replace(LIMITS, purchase_fraction=D("0.000000000000000001"))).reason == "zero_size"


def test_fixed_and_percentage_risk_keep_low_rao_at_full_database_precision():
    with localcontext() as context:
        context.prec = 8
        for equity in (10**68 + 999, 10**78 - 1):
            for risk, stop, expected in ((D("0.01"), D("0.01"), equity),
                                         (D("0.00017"), D("0.03"), equity * 17 // 3000)):
                fixed = Policy(risk_budget=risk, stop_distance=stop)
                plan = sized(cash_rao=equity, initial_rao=equity, peak_rao=equity, pool_rao=equity, risk=risk, stop=stop)
                assert _budget_rao(equity, fixed) == plan.inputs["caps_rao"]["risk_budget"] == expected


def test_whole_rao_never_rounds_or_converts_unknowns_to_zero():
    for invalid in (None, True, 1.25, "1", -1, D("-1"), D("0.5"), D("NaN"), D("sNaN"), D("Infinity")):
        assert whole_rao(invalid) is None
    for valid in (0, D("0"), D("1.000"), D(10**78 - 1)):
        assert whole_rao(valid) == int(valid)
    quote = SimpleNamespace(size_rao=5, output_rao=1, fee_rao=0, slippage_rao=0, price_impact=0, stale=False)
    assert usable_output(quote) == 1
    for value in (D("NaN"), D("Infinity")):
        assert _budget_rao(100, Policy(risk_budget=value, stop_distance=D("0.1"))) is None


@pytest.mark.parametrize(("field", "value"), [
    ("reserve_fraction", "-0.01"), ("purchase_fraction", "0"), ("risk_budget", "1.1"),
    ("stop_distance", "NaN"), ("max_drawdown_fraction", "Infinity"), ("max_pool_share", ""),
    ("max_price_impact", "0.0000000000000000001"), ("max_positions", "2.5"), ("valuation", "model_guess"),
])
def test_invalid_percentage_settings_are_rejected(field, value):
    with pytest.raises(ConfigError):
        parse_settings_form(form(**{field: value}), [1])


def test_restart_reconstructs_the_complete_policy_not_current_worker_defaults():
    parsed = parse_settings_form(form(), [1])
    row = SimpleNamespace()
    apply_policy(row, parsed.policy)
    restarted = stored_policy(row, PaperRiskLimits(100, False, "different-default"))
    assert restarted == POLICY and restarted.version == parsed.policy.version
    assert restarted.version == replace(POLICY, risk_budget=D("0.050000")).version
    assert restarted.version != replace(POLICY, capital=replace(LIMITS, max_positions=2)).version
    assert restarted.version != replace(POLICY, risk_budget=D("0.04")).version
    row.capital_policy = {**row.capital_policy, "quote_model": "unreviewed-model"}
    with pytest.raises(ConfigError, match="quote model"):
        stored_policy(row)
    assert parse_settings_form(form(risk_budget="", stop_distance=""), [1]).policy.risk_budget is None
    fixed = parse_settings_form(form(sizing_mode="fixed"), [1]).policy
    assert fixed.capital is None and fixed.version == "btrs-policy-v2"


def test_opening_capital_roundtrips_through_display_at_full_database_precision():
    opening = "9" * 69 + ".999999999"
    amount = parse_settings_form(form(opening_tao=opening), [1]).initial_tao_rao
    assert amount == 10**78 - 1
    assert format(layout.tao_amount(amount), "f") == opening
    assert ".999999999</span>" in layout.tao(amount)
