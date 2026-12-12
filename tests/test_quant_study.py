"""Observable-time, fee, and model boundaries for the research command (no DB or chain)."""

from copy import deepcopy
from datetime import datetime, timedelta
import json

import numpy as np
import pytest
from pydantic import ValidationError

from app.analytics.quant_archive import Archive
from app.analytics.quant_features import factor_rows
from app.analytics.quant_study import run_study
from app.analytics.regime_models import fit_regimes
from app.analytics.whale_tracking.migration import switch_basis, switch_outcome
from app.workers import analytics
from tests.fixtures.market.quant_archive import FIRST, RAO, STRIDE, fixture


def archive(data):
    return Archive.model_validate_json(json.dumps(data))


@pytest.fixture(scope="module")
def study():
    return run_study(archive(fixture()))


def test_cli_uses_real_entry_without_config_database_or_chain(tmp_path, monkeypatch, capsys, study):
    monkeypatch.setattr(analytics, "load_config", lambda *a, **k: pytest.fail("offline study loaded service configuration"))
    path = tmp_path / "archive.json"
    path.write_text(json.dumps(fixture()))
    assert analytics.main(["--quant-study", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["holdout"] == study["holdout"]
    assert not result["execution_enabled"] and result["data_kind"] == "synthetic"
    assert result["holdout"]["decisions"] == 44
    assert result["holdout"]["fusion_common_n"] == result["holdout"]["regime_common_n"] == 42
    assert result["holdout"]["abstained"] > 0
    path.write_text("{}")
    assert analytics.main(["--quant-study", str(path)]) == 2
    assert "invalid research archive" in capsys.readouterr().err


def test_training_and_calibration_are_purged_and_holdout_does_not_refit(study):
    train, calibration = study["fit"]["training_keys"], study["fit"]["calibration_keys"]
    assert len(train) == 70 and len(calibration) == 42
    assert max(k[2] for k in train) < study["spec"]["calibration_from"] <= min(k[0] for k in calibration)
    assert max(k[2] for k in calibration) < study["spec"]["test_from"]
    shorter = run_study(archive(fixture(70)))
    assert shorter["fit"] == study["fit"]
    assert shorter["decisions"] == study["decisions"][:len(shorter["decisions"])]
    assert shorter["migration"] == study["migration"][:len(shorter["migration"])]
    # A label can arrive for the old last pin. It may change the scorecard, not the decision.
    assert shorter["outcomes"][-1]["round_trip"] is None
    assert study["outcomes"][len(shorter["outcomes"]) - 1]["round_trip"] is not None


def test_filters_are_distributions_and_contributions_reconstruct_scores(study):
    transition = np.array(study["fit"]["regime_parameters"]["transition"])
    assert np.all(transition > 0) and np.allclose(transition.sum(axis=1), 1)
    for d in study["decisions"]:
        posterior = d["regime"]["filtered_probabilities"]
        assert sum(posterior) == pytest.approx(1)
        assert np.allclose(posterior @ transition, d["regime"]["next_state_probabilities"])
        s = d["fusion"]
        assert s["ridge_net_return"] == pytest.approx(s["ridge_intercept"] + sum(s["ridge_contributions"].values()))
        assert s["aggregate_score"] == pytest.approx(sum(s["aggregate_contributions"].values()))
        assert 0 <= s["ridge_probability"] <= 1
    assert fit_regimes([np.ones((30, 3))]) is None


def test_late_revisions_wrong_hash_and_future_cohort_cannot_change_earlier_features():
    data = fixture(8)
    pin = data["frames"][-1]
    expected = factor_rows(archive(data))
    for change in ("late_time", "late_block", "wrong_hash", "unknown_clock"):
        raw = deepcopy(data)
        cap = deepcopy(pin["captures"][0])
        cap["market"]["spot_price_rao"] *= 100
        if change == "late_time":
            cap["market"]["available_at"] = "2029-01-01T00:00:00Z"
        elif change == "late_block":
            cap["available_block"] = pin["block"] + 1
        elif change == "wrong_hash":
            cap["market"]["block_hash"] = "different-fork"
        else:
            cap["market"]["observed_at"] = None
        raw["frames"][-1]["captures"].append(cap)
        actual = factor_rows(archive(raw))
        for key in expected:
            assert actual[key].factors == expected[key].factors
    duplicate = deepcopy(pin["captures"][0])
    duplicate["market"]["spot_price_rao"] += 1
    pin["captures"].append(duplicate)
    with pytest.raises(ValueError, match="ambiguous"):
        factor_rows(archive(data))


def test_gap_and_reused_netuid_do_not_supply_old_lifecycle_history():
    data = fixture(8)
    cap = data["frames"][-1]["captures"][0]
    cap["market"]["lifecycle_id"] = 900
    for item in cap["trades"] + cap["quotes"]:
        item["lifecycle_id"] = 900
    del data["frames"][-3]
    rows = factor_rows(archive(data))
    block = data["frames"][-1]["block"]
    assert rows[block, 900].value("momentum_1") is None
    assert rows[block, 2].value("realized_volatility") is None
    assert rows[block, 2].value("relative_strength") is None


def test_feature_inputs_include_provenance_and_missing_is_not_observed_zero():
    data = fixture(6)
    pin = data["frames"][-1]
    a, b = pin["captures"]
    a["trades"], b["trades"] = [], None
    a["social"][0]["history_through_block"] = pin["block"]
    b["social"][0]["prior_resolved"] = b["social"][0]["prior_hits"] = 1
    rows = factor_rows(archive(data))
    row = rows[pin["block"], 1]
    assert row.value("net_flow_rao") == 0 and rows[pin["block"], 2].value("net_flow_rao") is None
    assert row.value("source_sentiment") is rows[pin["block"], 2].value("source_sentiment") is None
    for feature in row.factors.values():
        assert feature.as_of_block == pin["block"] and feature.source_id and feature.feature_version
        assert feature.observed_at <= feature.available_at <= row.frame.decision_at
        assert feature.inputs and bool(feature.missing_reason) == (feature.value is None)
    assert len(row.factors["momentum_window"].inputs) == 5
    assert row.factors["relative_strength"].parameters["peer_count"] == 2
    assert row.peers.members == (1, 2) and row.peers.source_id in row.factors["relative_strength"].inputs


def test_later_input_clocks_and_early_missing_values_are_auditable():
    data = fixture(7)
    pin = data["frames"][-1]
    cap = pin["captures"][0]
    call = cap["social"][0]
    call["available_at"] = cap["market"]["available_at"]
    rows = factor_rows(archive(data))
    feature = rows[pin["block"], 1].factors["source_sentiment"]
    assert feature.value is not None and feature.observed_at == feature.available_at
    warmup = rows[FIRST, 1].factors["relative_strength"]
    assert warmup.value is None and warmup.inputs and warmup.observed_at
    call["available_block"] = pin["block"] + 1
    assert factor_rows(archive(data))[pin["block"], 1].value("source_sentiment") is None


def test_archived_frames_require_consistent_network_grid_and_clock_proof():
    data = fixture(2)
    data["data_kind"] = "archived_observations"
    with pytest.raises(ValidationError, match="successor header"):
        archive(data)
    for frame in data["frames"]:
        next_time = datetime.fromisoformat(frame["decision_at"]) + timedelta(seconds=1)
        frame["successor"] = {"block": frame["block"] + 1, "block_hash": "successor", "parent_hash": frame["block_hash"],
                              "block_time": next_time.isoformat()}
    assert archive(data).frames[0].successor.parent_hash == data["frames"][0]["block_hash"]
    for key, bad in (("network", "other"), ("stride_blocks", 17)):
        altered = deepcopy(data)
        altered["frames"][0][key] = bad
        with pytest.raises(ValidationError, match="network or scan interval"):
            archive(altered)
    frame = data["frames"][0]
    frame["successor"]["parent_hash"] = "other-fork"
    with pytest.raises(ValidationError, match="successor"):
        archive(data)


def test_separate_lifecycles_and_events_deduplicate_detector_repeats():
    raw = fixture(8)
    raw["spec"].update(calibration_from=FIRST+STRIDE, test_from=FIRST+2*STRIDE)
    for frame in raw["frames"]:
        for cap in frame["captures"]:
            cap["trades"] *= 2
    end = run_study(archive(raw))["migration"][-1]
    assert len(end["edges"]) == 1 and end["edges"][0]["persistent"]
    edge = end["edges"][0]
    assert len(edge["evidence"]) == 4 and len(edge["sell_slots"]) == len(edge["buy_slots"]) == 4
    assert edge["matched_rao"] == sum(e["matched_rao"] for e in edge["evidence"])
    assert edge["whale_rotation_wallets"] == ["wallet-A"]
    assert end["whales"][0]["state"] == "distribution" and end["whales"][1]["state"] == "accumulation"
    assert end["entity_hypotheses"][0]["ownership_proven"] is False
    # An anonymous seller, or two public wallets linked solely by timing, do not finance this wallet.
    for f in raw["frames"]:
        for trade in f["captures"][0]["trades"]:
            trade["coldkey"] = ""
    raw["links"][0]["basis"] = "timing_only"
    end = run_study(archive(raw))["migration"][-1]
    assert not end["edges"] and not end["entity_hypotheses"] and end["anonymous_events"] == 4


def test_incomplete_universe_or_unknown_trade_scan_withholds_rotation():
    data = fixture(8)
    data["spec"].update(calibration_from=FIRST+STRIDE, test_from=FIRST+2*STRIDE)
    for key in ("unknown_universe", "missing_member", "unscanned"):
        raw = deepcopy(data)
        frame = raw["frames"][-2]
        if key == "unknown_universe":
            frame.pop("trade_universe")
        elif key == "missing_member":
            frame["captures"].pop()
        else:
            frame["captures"][0]["trades"] = None
        tail = run_study(archive(raw))["migration"][-1]
        assert tail["status"] == "incomplete_scan" and not tail["edges"]


def test_historical_fit_keeps_a_withheld_impact_from_becoming_an_entry():
    data = fixture(65)
    # Even an experiment that did not select impact as a predictor needs an executable entry.
    data["spec"]["factors"] = ["momentum_1", "relative_strength"]
    cap = data["frames"][-2]["captures"][0]
    q = next(q for q in cap["quotes"] if q["direction"] == "tao_to_alpha" and q["size_rao"] == RAO)
    q["price_impact"] = None
    result = run_study(archive(data))
    decision = next(d for d in result["decisions"] if d["lifecycle_id"] == 1 and d["block"] == cap["market"]["block_number"])
    assert decision["features"]["entry_impact"]["value"] is None
    assert decision["fusion"]["action"] == "ABSTAIN" and decision["fusion"]["reason"] == "missing_executable_entry"


def test_switch_compares_same_starting_holding_and_charges_each_quote_once(study):
    base = study["migration"][0]["edges"][0]["switch"]
    end = study["switch_outcomes"][0]["outcome"]
    assert base["source_alpha_rao"] > 0 and base["destination_alpha_rao"] > 0
    assert end["hold_tao_rao"] == study["outcomes"][0]["round_trip"]["output_tao_rao"]
    assert end["net_advantage_rao"] == end["switch_tao_rao"] - end["hold_tao_rao"]
    assert study["switch_outcomes"][-1]["outcome"] is None
    for outcome in study["outcomes"]:
        label = outcome["round_trip"]
        if label is not None:
            assert label["net_tao_rao"] == label["output_tao_rao"] - RAO
            assert label["entry_fee_tao_rao"] > 0 and label["exit_fee_alpha_rao"] > 0


def test_non_swap_costs_reduce_labels_and_require_an_exact_self_funded_switch():
    raw = fixture(6)
    raw["spec"].update(calibration_from=FIRST+STRIDE, test_from=FIRST+2*STRIDE, extra_cost_per_leg_rao=7)
    frame = raw["frames"][-2]
    archive_data = archive(raw)
    source, dest = archive_data.frames[-2].captures
    free = switch_basis(source, dest, RAO, 0)
    assert switch_basis(source, dest, RAO, 7)["status"] == "missing_executable_switch"
    # Supply an actual receipt at the smaller size. Changing its size alone must not invent the output.
    receipt = next(q for q in frame["captures"][1]["quotes"]
                   if q["direction"] == "tao_to_alpha" and q["size_rao"] == free["source_exit_tao_rao"])
    frame["captures"][1]["quotes"].append(dict(receipt, size_rao=receipt["size_rao"] - 14, output_rao=500))
    last_sell = next(q for q in raw["frames"][-1]["captures"][1]["quotes"] if q["direction"] == "alpha_to_tao")
    raw["frames"][-1]["captures"][1]["quotes"].append(dict(last_sell, size_rao=500, output_rao=900, fee_rao=1))
    archive_data = archive(raw)
    source, dest = archive_data.frames[-2].captures
    basis = switch_basis(source, dest, RAO, 7)
    outcome = switch_outcome(basis, *archive_data.frames[-1].captures)
    assert basis["funded_entry_tao_rao"] == basis["source_exit_tao_rao"] - 14
    assert outcome["switch_tao_rao"] == 893 and outcome["net_advantage_rao"] == 893 - outcome["hold_tao_rao"]
    label = run_study(archive_data)["outcomes"][0]["round_trip"]
    assert label["committed_tao_rao"] == RAO + 7 and label["net_tao_rao"] == label["output_tao_rao"] - RAO - 14


@pytest.mark.parametrize("field,bad", [("quality", "withheld"), ("model_version", "different-model"),
                                      ("size_rao", 1), ("quoted_at", "2029-01-01T00:00:00Z")])
def test_inexact_entry_quote_abstains_and_never_fabricates_a_label(field, bad):
    raw = fixture(65)
    pin = raw["frames"][-2]
    q = next(q for q in pin["captures"][0]["quotes"] if q["direction"] == "tao_to_alpha" and q["size_rao"] == RAO)
    q[field] = bad
    study = run_study(archive(raw))
    index = next(i for i,d in enumerate(study["decisions"]) if (d["block"],d["lifecycle_id"]) == (pin["block"],1))
    decision = study["decisions"][index]
    assert decision["fusion"]["action"] == "ABSTAIN" and decision["features"]["entry_impact"]["value"] is None
    assert study["outcomes"][index]["round_trip"] is None


def test_exact_rao_and_undersized_fit():
    data = fixture(6)
    data["spec"].update(calibration_from=FIRST+STRIDE, test_from=FIRST+2*STRIDE)
    large = 10**68 + 999
    data["frames"][-1]["captures"][1]["trades"][0].update(tao_net_rao=large, tao_gross_rao=large)
    study = run_study(archive(data))
    assert study["decisions"][-1]["features"]["inflow_rao"]["value"] == large
    assert study["holdout"]["decisions"] == study["holdout"]["abstained"]
    assert study["holdout"]["net_positive_brier"]["ridge"] is None
    data["frames"][-1]["captures"][1]["market"]["spot_price_rao"] = 1.5
    with pytest.raises(ValidationError):
        archive(data)
