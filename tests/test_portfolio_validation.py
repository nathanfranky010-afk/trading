"""Out-of-sample isolation, honest cost accounting, and inference through the production CLI."""

import json
import os
import random
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction

import pytest

from app.analytics.quant_archive import Archive
from app.backtesting.adaptive_sizing import choose_size
from app.backtesting.validation.archive_cli import write_once
from app.backtesting.validation.arms import NATIVE, PASSIVE, TRIALS, Rule, start_book
from app.backtesting.validation.statistics import bootstrap, paired_excess, ratios, selection_diagnostics
from app.backtesting.validation.study import Design, Replay, freeze, holdout
from app.strategy.adaptive_portfolio import CASH, MOMENTUM, STRATEGY, PortfolioPolicy
from app.workers import backtest
from tests.fixtures.market.portfolio_validation import partition
from tests.fixtures.market.quant_archive import RAO, STRIDE

CODE = {"test_build": "v1"}


def archive(raw):
    return Archive.model_validate_json(json.dumps(raw))


@pytest.fixture(scope="module")
def data():
    opts = {"development_slots": 72, "holdout_slots": 20, "first_fold": 27}
    dev = partition("development", **opts)
    future = partition("holdout", **opts)
    policy = PortfolioPolicy.model_validate_json(json.dumps(partition("policy")))
    manifest = freeze(archive(dev), policy, Design(6, 1, 20), CODE)
    return dev, future, policy, manifest


def test_walk_forward_uses_only_purged_training_and_keeps_all_losing_trials(data):
    dev, future, policy, m = data
    assert m["chosen"] in {r.name for r in TRIALS}
    assert len(m["folds"]) >= 2
    assert m["final_lookback_purge_slots"] == 25
    assert m["last_selection_mark"] + 2*STRIDE == m["first_holdout_feature"] == m["holdout_first"] - 25*STRIDE
    assert len(m["trials"]) == len(TRIALS) and all(t["result"] is not None for t in m["trials"])
    assert all(len(f["out_of_fold"]) == len(TRIALS) for f in m["folds"])
    for fold in m["folds"]:
        assert fold["last_train_mark"] + 2*STRIDE == fold["first_test_feature"]
        assert fold["first_test_feature"] + m["lookback_purge_slots"]*STRIDE == fold["test_first"]
        assert fold["test_last"] <= m["last_selection_mark"] < m["holdout_first"]
        assert fold["chosen_out_of_fold"] == fold["out_of_fold"][fold["chosen"]]
    with pytest.raises(ValueError, match="development must end"):
        freeze(archive({**dev, "frames": dev["frames"] + future["frames"]}), policy, Design(6, 1, 20), CODE)
    altered = deepcopy(dev)
    for frame in altered["frames"]:
        if frame["block"] >= m["folds"][0]["test_first"]:
            for cap in frame["captures"]:
                cap["quotes"] = []
    other = freeze(archive(altered), policy, Design(6, 1, 20), CODE)
    assert m["folds"][0]["training"] == other["folds"][0]["training"]
    assert m["folds"][0]["chosen"] == other["folds"][0]["chosen"]


def test_final_warmup_and_embargo_are_not_used_in_selection_or_diagnostics(data):
    dev, _, policy, m = data
    changed = deepcopy(dev)
    for f in changed["frames"]:
        if f["block"] > m["last_selection_mark"]:
            f["captures"] = []
    alt = freeze(archive(changed), policy, Design(6, 1, 20), CODE)
    assert alt["development_sha256"] != m["development_sha256"]
    for key in ("trials", "chosen", "comparators", "folds", "selection_diagnostics", "out_of_fold_consistency"):
        assert alt[key] == m[key]


def test_untradable_grid_is_preserved_without_selecting_a_winner(data):
    dev, _, policy, _ = data
    raw = deepcopy(dev)
    for f in raw["frames"]:
        for c in f["captures"]:
            c["quotes"] = []
    m = freeze(archive(raw), policy, Design(6, 1, 20), CODE)
    assert m["status"] == "insufficient" and m["chosen"] is None
    assert len(m["trials"]) == 8
    assert all(not trial["result"]["final_fit"]["selection_eligible"] for trial in m["trials"])
    assert m["selection_diagnostics"]["dsr"] is m["selection_diagnostics"]["pbo"] is None


def test_holdout_rejects_wrong_versions_backdated_links_overlap_and_shifted_endpoint(data):
    dev, future, policy, m = data
    original = archive(dev)
    def not_opened():
        pytest.fail("an invalid freeze accessed the holdout")
    with pytest.raises(ValueError, match="contract"):
        holdout({**m, "comparators": [CASH]}, original, not_opened, CODE)
    with pytest.raises(ValueError, match="implementation"):
        holdout(m, original, lambda: archive(future), {"test_build": "different"})
    with pytest.raises(ValueError, match="development archive"):
        holdout(m, archive({**dev, "links": []}), lambda: archive(future), CODE)
    with pytest.raises(ValueError, match="dataset_revision"):
        holdout(m, original, lambda: archive({**future, "dataset_revision": "different"}), CODE)
    for fs in ([dev["frames"][-1], *future["frames"]], future["frames"][:-1]):
        with pytest.raises(ValueError, match="predeclared interval"):
            holdout(m, original, lambda: archive({**future, "frames": fs}), CODE)
    link = {**future["links"][0], "source_id": "late-backfill"}
    with pytest.raises(ValueError, match="backdate"):
        holdout(m, original, lambda: archive({**future, "links": [link]}), CODE)


def test_incomplete_path_cannot_generate_risk_or_confidence_statistics(data):
    dev, future, _, m = data
    f = dict(future, frames=future["frames"][:3] + future["frames"][4:])
    report = holdout(m, archive(dev), lambda: archive(f), CODE)
    for arm in report["arms"].values():
        assert not arm["complete_path"]
        assert arm["expected_slots"] - arm["observed_slots"] == 1
        assert arm["max_drawdown_rao"] is None and arm["turnover"] is None
        assert arm["ratios"]["sharpe"] is None and arm["confidence_intervals"]["mean_net_per_slot_rao"] is None
    assert all(x["ci95_rao"] is None for x in report["paired_excess_vs_comparator"].values())


def test_missing_final_liquidation_preserves_open_lot_and_unknown_attribution(data):
    dev, future, _, m = data
    raw = deepcopy(future)
    for cap in raw["frames"][-1]["captures"]:
        cap["quotes"] = [q for q in cap["quotes"] if q["direction"] == "tao_to_alpha"]
    result = holdout(m, archive(dev), lambda: archive(raw), CODE)["arms"][PASSIVE]
    assert result["open"] == 1 and result["closed"] == 0 and result["terminal_net_rao"] is None
    assert result["lots"][0]["pnl_rao"] is None
    for buckets in result["attribution"].values():
        assert next(iter(buckets.values()))["net_pnl_rao"] is None


def test_cli_freezes_before_scoring_never_opens_database_and_reconciles_all_arms(data, tmp_path, monkeypatch, capsys):
    dev, future, policy, _ = data
    for name in ("load_config", "create_engine", "research_database_url", "chain_fetcher"):
        monkeypatch.setattr(backtest, name, lambda *a, **kw: pytest.fail("validation opened a service"))
    d, h, p, manifest = [tmp_path / (s + ".json") for s in ("dev", "holdout", "policy", "freeze")]
    d.write_text(json.dumps(dev))
    p.write_text(policy.model_dump_json())
    assert not h.exists()
    fit = ["validation-freeze", str(d), "--policy", str(p), "--manifest", str(manifest),
           "--holdout-slots", "20", "--fold-slots", "6"]
    assert backtest.main(fit) == 0
    frozen = json.loads(manifest.read_bytes())
    assert backtest.main(fit) == 2 and "already exists" in capsys.readouterr().err
    test = ["validation-holdout", str(manifest), str(d), str(h)]
    if os.name == "posix":
        import fcntl
        with manifest.open("rb") as locked:
            fcntl.flock(locked, fcntl.LOCK_EX)
            assert backtest.main(test) == 2 and "another process" in capsys.readouterr().err
    h.write_text(json.dumps(future))
    assert backtest.main(test) == 0
    target = tmp_path / "freeze.json.holdout.json"
    report = json.loads(target.read_bytes())
    assert not report["execution_enabled"] and not report["promotion"]
    assert report["manifest_sha256"] == frozen["manifest_sha256"]
    assert report["chosen_before_holdout"] == frozen["experiment"]["chosen"]
    assert set(report["paired_excess_vs_comparator"]) == set(report["arms"]) - {report["chosen_before_holdout"]}
    assert set(report["arms"]) == set(frozen["experiment"]["comparators"])
    assert {STRATEGY, NATIVE, PASSIVE, CASH} <= report["arms"].keys()
    assert len(report["arms"][PASSIVE]["fills"]) == 1 and report["arms"][PASSIVE]["open"] == 1
    assert not report["arms"][CASH]["fills"] and report["arms"][CASH]["terminal_net_rao"] == 0
    for name, arm in {**report["arms"], **report["selected_execution_sensitivities"]}.items():
        cash = policy.initial_tao_rao
        alpha = {}
        fees, slip, external, spread, volume = 0, 0, 0, 0, 0
        for fill in arm["fills"]:
            delay = 2 if name == "two_slot_delay" else 1
            assert fill["due_block"] == fill["observed_block"] == fill["decision_block"] + delay*STRIDE
            q, life = fill["receipt"], fill["lifecycle_id"]
            bps = 25 if name == "wider_spread" else 0
            buy = fill["side"] == "BUY"
            notional = q["input_rao"] if buy else q["output_rao"]
            charge = (notional*bps + 9999)//10_000
            assert q.get("modeled_spread_tao_rao", 0) == charge
            spread += charge
            external += q["non_swap_cost_tao_rao"]
            slip += q["slippage_tao_rao"]
            volume += notional
            if buy:
                assert life not in alpha
                alpha[life] = q["output_rao"]
                fees += q["fee_rao"]
            else:
                assert alpha.pop(life) == q["input_rao"]
            cash += (-notional if buy else notional) - charge - q["non_swap_cost_tao_rao"]
            assert cash == fill["cash_after_rao"]
        costs = arm["costs"]
        assert [fees, slip, external, spread, volume] == [
            costs["buy_fee_tao_rao"], costs["slippage_tao_rao"], costs["external_tao_rao"],
            costs["modeled_spread_tao_rao"], arm["traded_tao_rao"]]
        assert sum(lot["pnl_rao"] for lot in arm["lots"]) == arm["terminal_net_rao"]
        for groups in arm["attribution"].values():
            assert sum(g["net_pnl_rao"] for g in groups.values()) == arm["terminal_net_rao"]
    # Even with unreadable/missing input the repeat must fail before opening another holdout.
    h.unlink()
    assert backtest.main(test) == 2 and "already exists" in capsys.readouterr().err
    assert json.loads(target.read_bytes()) == report
    corrupt = tmp_path / "tampered.json"
    frozen["experiment"]["chosen"] = CASH
    corrupt.write_text(json.dumps(frozen))
    assert backtest.main(["validation-holdout", str(corrupt), str(d), str(h)]) == 2
    assert "integrity" in capsys.readouterr().err


def test_native_momentum_rule_uses_observed_bars_and_a_real_volume_confirmation(data):
    dev, _, policy, _ = data
    raw = deepcopy({**dev, "frames": dev["frames"][:26]})
    for i, frame in enumerate(raw["frames"]):
        cap = frame["captures"][0]
        cap["market"]["spot_price_rao"] = (i+1)*RAO
        amount = (4 if i == 25 else 1)*RAO
        cap["trades"] = [dict(cap["trades"][0], tx_type="alpha_buy", tao_gross_rao=amount, tao_net_rao=amount)]
    def native_signal():
        replay = Replay(archive(raw), policy)
        book = start_book(Rule(NATIVE), policy.initial_tao_rao, replay.rows, 1)
        return book.signal(replay.pins[raw["frames"][-1]["block"]], 1, False)[0]
    assert native_signal() == "BUY"
    raw["frames"][8]["captures"][0]["trades"] = None
    assert native_signal() == "BLOCKED"


def test_spread_is_a_separate_rounded_native_charge_and_cannot_overspend(data):
    dev, _, policy, _ = data
    series = Replay(archive(dev), policy)
    pin = replace(series.pins[1240], half_spread_bps=25)
    size = RAO
    buy, reason = pin.quote(2, "tao_to_alpha", size)
    assert reason is None and buy.debit == size + pin.extra_cost + 2_500_000
    sell, _ = pin.liquidation(2, buy.quote.output_rao)
    amount = sell.quote.output_rao
    assert sell.proceeds == amount - pin.extra_cost - ((amount*25+9999)//10000)
    assert choose_size(pin, MOMENTUM, 2, policy.initial_tao_rao, {}, policy.initial_tao_rao,
                       Fraction(0), fixed_size=size)[1] == "fixed_size_exceeds_cap"


def test_block_inference_and_overfitting_gate_short_flat_missing_and_dependent_series():
    assert bootstrap(None, [])["mean_net_per_slot_rao"] is None
    repeated = [10**62 + 1] * 33
    ci = bootstrap(repeated, [(1, n) for n in repeated])
    assert ci["mean_net_per_slot_rao"] == ci["mean_net_per_closed_trade_rao"] == [repeated[0]]*2
    arm = {"complete_path": True, "equity_path": list(enumerate([10**62 + i*i for i in range(40)]))}
    assert paired_excess(arm, arm)["ci95_rao"] == [0, 0]
    assert ratios((0.0,)*50)["sharpe"] is None
    assert ratios((-1.0,1.0)*25)["reason"] == "serial_dependence"
    assert selection_diagnostics({"a":None}, "a")["pbo"] is None
    rng = random.Random(751)
    paths = {}
    for k in range(5):
        values = [10**12]
        for _ in range(360):
            values.append(values[-1] + rng.randrange(-500, 520) + k)
        paths[str(k)] = values
    winner = max(paths, key=lambda k: paths[k][-1])
    result = selection_diagnostics(paths, winner)
    assert 0 <= result["dsr"] <= 1 and 0 <= result["pbo"] <= 1


def test_write_once_does_not_truncate_a_previous_failed_experiment(tmp_path):
    target = tmp_path / "experiment.json"
    write_once(target, {"state":"insufficient"})
    with pytest.raises(FileExistsError):
        write_once(target, {"state":"positive"})
    assert target.read_text() == '{"state":"insufficient"}\n'
    assert list(tmp_path.iterdir()) == [target]
