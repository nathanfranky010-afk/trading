"""Research-only strategy, exact receipts, point-in-time actor attribution and joint portfolio risk."""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
import json

import pytest
from pydantic import ValidationError

from app.analytics.quant_archive import Archive
from app.analytics.quant_features import factor_rows
from app.analytics.whale_tracking.participation import participation
from app.backtesting.adaptive_portfolio import ResearchBook, run_portfolio_study
from app.backtesting.adaptive_sizing import Pin, choose_size
from app.backtesting.execution.archived_quote import receipt
from app.risk.portfolio_tail import ScenarioWindow, expected_shortfall_rao
from app.strategy.adaptive_portfolio import CASH, MOMENTUM, STRATEGY, PortfolioPolicy
from app.workers import backtest
from tests.fixtures.market.adaptive_portfolio import adaptive_fixture, policy
from tests.fixtures.market.quant_archive import FIRST, RAO, STRIDE, fixture


def parse(raw):
    return Archive.model_validate_json(json.dumps(raw))


def rules(**settings):
    return PortfolioPolicy.model_validate_json(json.dumps({**policy(), **settings}))


def make_pin(archive, block, p):
    rows = factor_rows(archive)
    frame = next(f for f in archive.frames if f.block == block)
    lives = frame.visible(archive.spec.stride_blocks)
    return Pin.at(archive, frame, rows, lives, p)


@pytest.fixture(scope="module")
def opening_pin():
    a = parse(adaptive_fixture(26))
    return make_pin(a, a.spec.test_from, rules())


def test_cli_reconciles_delayed_receipts_fees_open_positions_and_cash(tmp_path, monkeypatch, capsys):
    raw = adaptive_fixture()
    archive = parse(raw)
    for name in ("load_config", "research_database_url", "create_engine", "chain_fetcher"):
        monkeypatch.setattr(backtest, name, lambda *a, **kw: pytest.fail("offline mode opened a service"))
    path, pol = tmp_path / "capture.json", tmp_path / "policy.json"
    path.write_text(json.dumps(raw))
    pol.write_text(json.dumps(policy()))
    args = ["adaptive-portfolio", str(path), "--policy", str(pol)]
    assert backtest.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["execution_enabled"] is False and report["adaptive_learning"]["evaluated"] is False
    assert report["holdout_frames"] == 40 and report["data_kind"] == "synthetic"
    assert set(report["arms"]) == {CASH, MOMENTUM, STRATEGY}
    initial = policy()["initial_tao_rao"]
    pins = {f.block: f for f in archive.frames}
    fee = raw["spec"]["extra_cost_per_leg_rao"]
    for key, arm in report["arms"].items():
        cash, holdings, realized, costs = initial, {}, 0, {}
        for frame in arm["frames"]:
            for a in frame["attempts"]:
                assert a["observed_block"] == a["decision_block"] + STRIDE
                if a["status"] != "simulated_fill":
                    continue
                q = a["receipt"]
                life = str(a["lifecycle_id"])
                cap = pins[frame["block"]].visible(STRIDE)[a["lifecycle_id"]]
                observed = cap.quote(q["direction"], a["input_rao"])
                assert q["output_rao"] == observed.output_rao and q["block_hash"] == frame["block_hash"]
                assert q["slippage_tao_rao"] == observed.slippage_rao and q["fee_rao"] == observed.fee_rao
                assert q["age_microseconds"] == 2_000_000 and q["fee_check"] == "match"
                if a["side"] == "BUY":
                    debit = a["input_rao"] + fee
                    assert q["fee_asset"] == "TAO" and life not in holdings
                    cash -= debit
                    assert cash > initial // 10
                    holdings[life], costs[life] = q["output_rao"], debit
                else:
                    assert q["fee_asset"] == "ALPHA" and holdings.pop(life) == a["input_rao"]
                    net = q["output_rao"] - fee
                    cash += net
                    realized += net - costs.pop(life)
                assert a["cash_after_rao"] == cash
            assert frame["cash_rao"] == cash and frame["positions_alpha_rao"] == holdings
            markets = pins[frame["block"]].visible(STRIDE)
            expected = cash + sum(markets[int(life)].quote("alpha_to_tao", size).output_rao - fee
                                  for life, size in holdings.items())
            assert frame["equity_rao"] == expected
        summary = arm["summary"]
        assert summary["terminal_net_pnl_rao"] == expected - initial and summary["realized_net_pnl_rao"] == realized
        if key == CASH:
            assert summary["simulated_fills"] == 0 and summary["terminal_net_pnl_rao"] == 0
        else:
            assert summary["closed_trades"] > 0 and summary["end_open_positions"] == 1
    del_policy = policy()
    del del_policy["risk_fraction"]
    pol.write_text(json.dumps(del_policy))
    assert backtest.main(args) == 2 and "risk_fraction" in capsys.readouterr().err


def test_future_frames_and_future_links_cannot_change_observed_prefix():
    full = adaptive_fixture(43)
    truncated = {**full, "frames": full["frames"][:33]}
    first = run_portfolio_study(parse(truncated), rules())
    late = deepcopy(full["links"][0])
    late.update(wallet="follower-2", entity="group-2", available_block=FIRST+35*STRIDE)
    full["links"].append(late)
    second = run_portfolio_study(parse(full), rules())
    n = first["holdout_frames"]
    assert first["market_evidence"] == second["market_evidence"][:n]
    for arm in (STRATEGY, MOMENTUM, CASH):
        assert first["arms"][arm]["frames"] == second["arms"][arm]["frames"][:n]


@pytest.mark.parametrize("change,refusal", [("gap", "missing_scheduled_pin"), ("absent", "missing_exact_quote"),
                                           ("stale", "stale_quote"), ("spec", "unsupported_spec")])
def test_missing_or_unusable_fill_cannot_be_delayed_resized_or_spot_priced(change, refusal):
    raw = adaptive_fixture(29)
    due = raw["frames"][25]
    cap = due["captures"][1]
    buy_size = 3*RAO//4
    if change == "gap":
        raw["frames"].pop(25)
    elif change == "absent":
        cap["quotes"] = [q for q in cap["quotes"] if (q["direction"], q["size_rao"]) != ("tao_to_alpha", buy_size)]
    elif change == "stale":
        due["decision_at"] = (datetime.fromisoformat(due["decision_at"]) + timedelta(seconds=30)).isoformat()
    else:
        due["runtime_spec_version"] = 999_999
    arm = run_portfolio_study(parse(raw), rules())["arms"][STRATEGY]
    signal = next(e for e in arm["frames"][0]["entries"] if e["action"] == "BUY_NEXT_PIN")
    assert signal["choice"]["buy"]["input_rao"] == buy_size
    at_fill = arm["frames"][1]
    assert at_fill["attempts"][0]["refusal"] == refusal
    assert at_fill["cash_rao"] == policy()["initial_tao_rao"] and not at_fill["positions_alpha_rao"]


def test_open_holding_without_exact_exit_is_unpriced_and_not_deleted():
    raw = adaptive_fixture(30)
    buy = next(q for q in raw["frames"][25]["captures"][1]["quotes"]
               if (q["direction"], q["size_rao"]) == ("tao_to_alpha", 3*RAO//4))
    cap = raw["frames"][26]["captures"][1]
    cap["quotes"] = [q for q in cap["quotes"] if (q["direction"], q["size_rao"]) != ("alpha_to_tao", buy["output_rao"])]
    cap["market"]["spot_price_rao"] *= 12  # not a substitute for the missing liquidation
    result = run_portfolio_study(parse(raw), rules())["arms"][STRATEGY]
    frame = result["frames"][2]
    assert frame["equity_rao"] is None and frame["portfolio_es_rao"] is None
    assert frame["holdings"][0]["action"] == "HOLD_UNPRICED" and frame["positions_alpha_rao"][2] == buy["output_rao"]
    assert result["summary"]["max_drawdown_rao"] is None and result["summary"]["complete_mark_path"] is False


def test_stress_uses_past_exact_exit_only_never_instead_of_the_current_mark():
    raw = adaptive_fixture(27)
    earlier, current = raw["frames"][24:26]
    life = 2
    buy = next(q for q in earlier["captures"][1]["quotes"] if (q["direction"], q["size_rao"]) == ("tao_to_alpha", RAO))
    qty = buy["output_rao"]
    historical = next(q for q in earlier["captures"][1]["quotes"] if (q["direction"], q["size_rao"]) == ("alpha_to_tao", qty))
    historical["output_rao"] = RAO//4
    pin = make_pin(parse(raw), current["block"], rules())
    mark, _ = pin.liquidation(life, qty)
    stress = pin.exit_stress(life, mark)
    assert mark.quote.block_number == current["block"] and mark.proceeds > stress.proceeds
    assert stress.worst_receipt.quote.block_number == earlier["block"]
    assert stress.proceeds == RAO//4 - raw["spec"]["extra_cost_per_leg_rao"]
    current["captures"][1]["quotes"] = [q for q in current["captures"][1]["quotes"]
                                       if (q["direction"], q["size_rao"]) != ("alpha_to_tao", qty)]
    assert make_pin(parse(raw), current["block"], rules()).liquidation(life, qty)[0] is None


def test_a_future_only_quote_size_cannot_change_even_an_abstention_reason():
    raw = adaptive_fixture(25)
    cap = raw["frames"][-1]["captures"][1]
    q = next(q for q in cap["quotes"] if q["direction"] == "tao_to_alpha")
    cap["quotes"] = [q for q in cap["quotes"] if q["direction"] != "tao_to_alpha"]
    def entries():
        return run_portfolio_study(parse(raw), rules())["arms"][MOMENTUM]["frames"][0]["entries"]
    before = entries()
    cap["quotes"].append(dict(q, quoted_at="2029-01-01T00:00:00Z"))
    assert entries() == before and before[-1]["reasons"] == ["no_quoted_size_within_cap"]


def test_regime_and_corroborated_social_gates_do_not_count_reposts_or_future_history():
    raw = adaptive_fixture(25)
    cap = raw["frames"][-1]["captures"][1]
    pin = make_pin(parse(raw), raw["spec"]["test_from"], rules(require_social=True))
    assert pin.readings[2].entry_reasons(STRATEGY, pin.policy) == []
    for change in ("repost", "unresolved", "high_volatility"):
        modified = deepcopy(raw)
        calls = modified["frames"][-1]["captures"][1]["social"]
        if change == "repost":
            calls[1]["post_id"] = cap["social"][0]["post_id"]
        if change == "unresolved":
            calls[1]["history_through_block"] = raw["spec"]["test_from"]
        alt = make_pin(parse(modified), pin.frame.block, pin.policy).readings[2]
        if change == "high_volatility":
            alt = replace(alt, regime={**alt.regime, "volatility": "high"})
        assert alt.entry_reasons(STRATEGY, pin.policy) and alt.entry_reasons(MOMENTUM, pin.policy) == []


def test_actor_grouping_round_trips_and_independent_follow_through():
    raw = fixture(4)
    raw["spec"]["whale_min_rao"] = 100
    raw["links"] = []
    def event(f, wallet, amount, lag, index, buy=True):
        base = f["captures"][0]["market"]
        return dict(tx_type="alpha_buy" if buy else "alpha_sell", lifecycle_id=1, coldkey=wallet,
                    block_number=f["block"]-lag, block_time=base["event_time"], event_index=index,
                    tao_net_rao=amount if buy else None, tao_gross_rao=amount, alpha_gross_rao=amount)
    for frame in raw["frames"]:
        for cap in frame["captures"]:
            cap["trades"] = []
    earlier, last = raw["frames"][-2:]
    earlier["captures"][0]["trades"] = [event(earlier, "lead-a", 60, 0, 1)]
    last["captures"][0]["trades"] = [
        event(last, "lead-b", 60, 1, 2), event(last, "follower", 15, 0, 3),
        event(last, "churn", 250, 0, 4), event(last, "churn", 250, 0, 5, False),
        event(last, "seller", 150, 0, 6, False),
    ]
    last["captures"][0]["trades"] *= 2  # repeated detections must not double any quantity
    def observe():
        a = parse(raw)
        return participation(a, a.frames[-1], [f.visible(STRIDE).get(1) for f in a.frames])
    def claim(w, basis, source):
        return dict(wallet=w, entity="candidate", basis=basis, strength="0.9", source_id=source,
                    available_block=FIRST, available_at=raw["frames"][0]["captures"][0]["market"]["available_at"])
    assert observe()["accumulators"] == []
    raw["links"] = [claim("lead-a", "signed_attestation", "a"), claim("lead-b", "public_label", "b1"),
                    claim("lead-b", "public_label", "b2")]
    view = observe()
    assert view["actors"]["entity:candidate"]["net_alpha_rao"] == 120
    assert view["actors"]["wallet:churn"]["buy_then_sell_alpha_rao"] == 250
    assert view["distributors"] == ["wallet:seller"]
    assert view["follow_through"] == [{"lead": "entity:candidate", "follower": "wallet:follower",
                                       "after_block": last["block"]-1, "subsequent_net_alpha_rao": 15}]
    raw["links"].append(claim("follower", "shared_funding", "weak"))
    assert not observe()["follow_through"] and "wallet:follower" in observe()["actors"]
    raw["links"][-1]["basis"] = "timing_only"
    assert observe()["follow_through"] == view["follow_through"]
    earlier["captures"][0]["trades"] = None
    assert observe()["status"] == "unknown"


def test_es_uses_fractional_tail_mass_integer_loss_and_synchronized_joint_returns():
    assert expected_shortfall_rao([100, 40, 20, -80, -90], Decimal("0.7")) == 80
    assert expected_shortfall_rao([101, 40, 20, -80, -90], Decimal("0.7")) == 81
    column = (Fraction(1, 10), Fraction(-1, 10))
    scenarios = ScenarioWindow((1, 2, 3), {1: column, 2: tuple(-r for r in column)})
    amount = 10**68 + 9
    assert scenarios.portfolio_es({1: amount}, Decimal("0.5")) == (amount + 9)//10
    assert scenarios.portfolio_es({1: 100, 2: 100}, Decimal("0.5"), entry_drag=7) == 7
    assert scenarios.portfolio_es({3: 100}, Decimal("0.5")) is None
    assert scenarios.correlations(1, [2]) == {2: Decimal(-1)}
    with pytest.raises(ValidationError, match="tail observation"):
        rules(es_confidence="0.999")


def test_size_changes_with_correlation_es_depth_and_independent_risk(opening_pin):
    pin = opening_pin
    p = policy()
    size = 3*RAO//4
    cash, values, peak = 90*RAO, {1: 10*RAO}, 100*RAO
    column = tuple(Fraction((-1)**i, 1000) for i in range(pin.policy.risk_lookback))
    p["capital"]["max_correlated_share"] = "0.105"
    def decision(other_column, **changes):
        config = rules(**{**p, **changes})
        scenarios = ScenarioWindow(pin.scenarios.blocks, {1: column, 2: other_column})
        current = replace(pin, policy=config, scenarios=scenarios)
        return choose_size(current, MOMENTUM, 2, cash, values, peak, Fraction(1, 100), fixed_size=size)
    opposite = tuple(-r for r in column)
    assert decision(column)[1] == "fixed_size_exceeds_cap"
    approved, reason = decision(opposite)
    assert reason is None and approved.cap["target_rao"] == RAO
    assert decision(opposite, risk_fraction="0.0001")[1] == "fixed_size_exceeds_cap"
    assert decision(opposite, capital={**p["capital"], "max_pool_share": "0.0001"})[1] == "fixed_size_exceeds_cap"
    assert decision(opposite, max_es_fraction="0.000001")[1] == "portfolio_es_cap"
    assert decision(opposite, capital={**p["capital"], "reserve_fraction": "0.90"})[1] == "protected_reserve"


def test_better_destination_alone_is_not_an_exit_and_switch_must_be_funded(opening_pin):
    pin = opening_pin
    book = ResearchBook(STRATEGY, pin.policy.initial_tao_rao)
    buy, _ = pin.quote(1, "tao_to_alpha", RAO)
    book.ledger.post_buy("fixture-opening", 1, buy.debit, buy.quote.output_rao)
    book.entry_cost[1] = buy.debit
    source = replace(pin.readings[1], deterioration=(), gross_forecast=Fraction(0))
    alt = replace(pin, readings={1: source, 2: pin.readings[2]})
    marks = book.mark(alt)
    unchanged = book.review_holding(alt, 1, marks, [2])
    assert unchanged["action"] == "HOLD" and unchanged["gain_over_hold_rao"] > 0 and not book.pending
    dest = unchanged["funded_alternative"]
    assert dest["cash_debit_rao"] <= unchanged["net_exit_rao"]
    expected_stress = unchanged["full_exit"]["output_rao"] * 965 // 1000 - pin.extra_cost
    assert unchanged["stressed_net_exit_rao"] == expected_stress
    weakened = replace(alt, readings={**alt.readings, 1: replace(source, deterioration=("liquidity_contraction",))})
    exit_plan = book.review_holding(weakened, 1, marks, [2])
    assert exit_plan["reasons"] == ["superior_funded_net_alternative"]
    assert len(book.pending) == 1 and book.pending[0].side == "SELL"  # never spend hypothetical proceeds


def test_drawdown_latches_and_only_a_full_priced_exit_can_flatten():
    raw = adaptive_fixture(42)
    p = policy()
    p["capital"]["max_drawdown_fraction"] = "0.004"
    cap = raw["frames"][26]["captures"][1]
    for q in cap["quotes"]:
        if q["direction"] == "alpha_to_tao":
            q["output_rao"] //= 10
    arm = run_portfolio_study(parse(raw), rules(**p))["arms"][STRATEGY]
    breach = arm["frames"][2]
    assert breach["drawdown_halted"] and "drawdown_halt" in breach["holdings"][0]["reasons"]
    next_pin = arm["frames"][3]
    assert next_pin["attempts"][0]["side"] == "SELL" and not next_pin["positions_alpha_rao"]
    assert all(f["drawdown_halted"] and not any(e["action"] == "BUY_NEXT_PIN" for e in f["entries"])
               for f in arm["frames"][2:])


def test_old_unknown_spec_and_mismatched_or_thin_receipts_are_not_fills():
    raw = adaptive_fixture(2)
    raw["frames"][0].pop("runtime_spec_version")
    def quote_reason():
        a = parse(raw)
        frame = a.frames[0]
        return receipt(frame, frame.captures[0], "tao_to_alpha", RAO, 15, 0)[1]
    assert quote_reason() == "missing_runtime_spec"
    assert "runtime_spec_version" not in parse(raw).frames[0].model_dump_json()
    raw["frames"][0]["runtime_spec_version"] = 492
    q = next(q for q in raw["frames"][0]["captures"][0]["quotes"] if (q["direction"], q["size_rao"]) == ("tao_to_alpha", RAO))
    q["fee_rao"] += 1
    assert quote_reason() == "runtime_fee_mismatch"
    q["price_impact"] = None
    assert quote_reason() == "missing_slippage_or_impact"
