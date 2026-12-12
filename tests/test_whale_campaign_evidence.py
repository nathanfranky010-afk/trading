"""Independent test receipts exercise the real archived-quote and source-file paths."""

import json
from dataclasses import replace
from datetime import datetime, timezone
from zipfile import ZipFile

import pytest

from app.analytics.whale_tracking.campaign_evidence import ChainIndex, EVENT_SCHEMA, QuoteTape
from app.analytics.whale_tracking.campaigns import observe
from app.workers.whale_campaigns import run
from tests.test_whale_campaigns import OTHER, POLICY, WALLET, alert, file_with, msg

T = 220000


def event(**changes):
    return {"schema_version": EVENT_SCHEMA, "network": "finney", "finalized": True, "source_id": "test-only/receipt",
            "block": 90, "block_hash": "0x" + "a" * 64, "block_time": T - 5, "available_at": T,
            "extrinsic_index": 2, "event_index": 7, "wallet": WALLET, "netuid": 4, "lifecycle_id": 44,
            "side": "BUY", "alpha_rao": 51001, "tao_rao": 20001, **changes}


def write_events(tmp_path, events):
    path = tmp_path / "events.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in events))
    return path


def utc(s):
    return datetime.fromtimestamp(s, timezone.utc).isoformat()


def frame(block, time, side, size, output):
    h = f"0x{block:064x}"
    market = {"lifecycle_id": 44, "block_number": block, "block_hash": h, "event_time": utc(time),
              "available_at": utc(time+2), "observed_at": utc(time+1), "quality": "complete", "source_id": "test-only/market",
              "tao_reserve_rao": 500000, "alpha_reserve_rao": 800000, "spot_price_rao": 50000, "fee_rate": 33}
    q = {"lifecycle_id": 44, "block_number": block, "direction": side, "size_rao": size, "output_rao": output,
         "fee_rao": 5, "slippage_rao": 10, "price_impact": "0.01", "model_version": "btas-liquidity-v1",
         "quality": "complete", "quoted_at": utc(time+1)}
    return {"network": "finney", "stride_blocks": 1, "block": block, "block_hash": h, "decision_at": utc(time+2),
            "successor": {"block": block+1, "block_hash": f"0x{block+1:064x}", "parent_hash": h, "block_time": utc(time+12)},
            "captures": [{"market": market, "available_block": block, "netuid": 4, "quotes": [q]}]}


def quote_doc():
    return {"schema_version": "btis-quant-capture-v1", "network": "finney", "dataset_revision": "unit-test-not-chain-evidence",
            "data_kind": "archived_observations", "spec": {"stride_blocks": 1, "reference_rao": 1000, "extra_cost_per_leg_rao": 3,
                                                          "whale_min_rao": 1000, "calibration_from": 0, "test_from": 1},
            "frames": [frame(96, T+60, "tao_to_alpha", 1000, 1500), frame(390, T+3600, "alpha_to_tao", 1500, 990)]}


def write_quotes(tmp_path, doc):
    path = tmp_path / "quotes.json"
    path.write_text(json.dumps(doc))
    return path


def test_message_ref_is_not_event_identity_inventory_or_an_exhaustive_chain_scan(tmp_path):
    a = alert(1, T, 90)
    single = event(inventory_scope="coldkey_lifecycle_all_hotkeys", inventory_before_alpha_rao=0, inventory_after_alpha_rao=48000)
    evidence = ChainIndex.load(write_events(tmp_path, [single, single, event(event_index=8, wallet=OTHER)]))
    match = evidence.reconcile(a)
    assert evidence.count == 2 and match["inventory_transition"] == "buy_from_zero"
    assert match["event"]["tao_rao"] != a.tao_rao and match["event"]["event_index"] == 7
    assert evidence.reconcile(replace(a, block=89))["status"] == "extrinsic_not_in_extract"
    assert evidence.reconcile(replace(a, side="SELL"))["status"] == "no_matching_swap_in_extract"
    assert evidence.reconcile(replace(a, published=T-6))["status"] == "event_clock_after_or_missing_alert_time"
    assert ChainIndex.load(write_events(tmp_path, [single, event(event_index=10)])).reconcile(a)["status"] == "ambiguous_event"


@pytest.mark.parametrize(("after", "label"), [(0, "exit_to_zero"), (1, "partial_sell")])
def test_zero_inventory_is_distinct_from_partial_sale_or_unknown(tmp_path, after, label):
    a = alert(1, T, 90, side="SELL")
    e = event(side="SELL", inventory_scope="coldkey_lifecycle_all_hotkeys", inventory_before_alpha_rao=5000,
              inventory_after_alpha_rao=after)
    assert ChainIndex.load(write_events(tmp_path, [e])).reconcile(a)["inventory_transition"] == label
    assert ChainIndex.load(write_events(tmp_path, [event(side="SELL")])).reconcile(a)["inventory_transition"] == "unavailable"


@pytest.mark.parametrize("changes", [{"finalized": False}, {"network": "test"}, {"tao_rao": 1.4}, {"tao_rao": True},
                                     {"block_hash": "not-a-hash"}, {"inventory_before_alpha_rao": 0}, {"available_at": 5}])
def test_invalid_or_unfinalized_event_extract_rejected(tmp_path, changes):
    with pytest.raises(ValueError):
        ChainIndex.load(write_events(tmp_path, [event(**changes)]))


@pytest.mark.parametrize("second", [event(tao_rao=333), event(event_index=12, block_hash="0x"+"b"*64)])
def test_conflicting_canonical_evidence_cannot_double_count(tmp_path, second):
    with pytest.raises(ValueError, match="conflicting"):
        ChainIndex.load(write_events(tmp_path, [event(), second]))


def test_archived_cost_uses_actual_alpha_size_fees_once_and_two_extra_costs(tmp_path):
    row = observe([alert(1, T, 90)], 1, POLICY)[0]
    evidence = ChainIndex.load(write_events(tmp_path, [event()]))
    matched = evidence.reconcile(row.alert)
    tape = QuoteTape.load(write_quotes(tmp_path, quote_doc()), evidence)
    outcome = tape.outcome(row, matched, POLICY)
    assert outcome["status"] == "quoted_counterfactual" and outcome["no_trade_net_tao_rao"] == 0
    assert (outcome["input_tao_rao"], outcome["alpha_rao"], outcome["output_tao_rao"]) == (1000, 1500, 990)
    assert outcome["net_tao_rao"] == -16 and outcome["entry_fee_tao_rao"] == outcome["exit_fee_alpha_rao"] == 5
    sell = observe([replace(row.alert, side="SELL")], 1, POLICY)[0]
    assert tape.outcome(sell, matched, POLICY)["status"] == "sell_not_a_short"
    assert tape.outcome(row, {"status": "no_match"}, POLICY)["status"] == "requires_matched_event"
    assert tape.outcome(row, {**matched, "event": event(available_at=T+80)}, POLICY)["status"] == "entry_stale_pin_or_late_evidence"
    assert tape.outcome(row, matched, replace(POLICY, test_from=T+1000))["status"] == "cross_split"


@pytest.mark.parametrize(("change", "status"), [("no_exact_size", "missing_or_unusable_exact_size_quote"),
                                                ("later_good_quote", "missing_or_unusable_exact_size_quote"),
                                                ("stale_pin", "entry_stale_pin_or_late_evidence"),
                                                ("changed_netuid", "exit_missing_lifecycle")])
def test_bad_first_pin_cannot_be_replaced_by_a_later_better_quote(tmp_path, change, status):
    doc = quote_doc()
    first = doc["frames"][0]["captures"][0]
    last = doc["frames"][-1]["captures"][0]
    if change == "no_exact_size":
        last["quotes"][0]["size_rao"] += 1
    elif change == "later_good_quote":
        first["quotes"] = []
        doc["frames"].insert(1, frame(100, T+120, "tao_to_alpha", 1000, 1500))
    elif change == "stale_pin":
        first["market"]["event_time"] = utc(T+1)
    else:
        last["netuid"] = 5
    row = observe([alert(1, T, 90)], 1, POLICY)[0]
    chain = ChainIndex.load(write_events(tmp_path, [event()]))
    tape = QuoteTape.load(write_quotes(tmp_path, doc), chain)
    assert tape.outcome(row, chain.reconcile(row.alert), POLICY)["status"] == status


def test_observational_study_refuses_synthetic_quotes_or_conflicting_block(tmp_path):
    doc = quote_doc()
    chain = ChainIndex.load(write_events(tmp_path, [event(block=96)]))
    with pytest.raises(ValueError, match="disagree"):
        QuoteTape.load(write_quotes(tmp_path, doc), chain)
    doc["data_kind"] = "synthetic"
    with pytest.raises(ValueError, match="observational"):
        QuoteTape.load(write_quotes(tmp_path, doc), ChainIndex())


def test_cli_enrichment_is_separate_from_decision_features(tmp_path):
    m = msg(90, T)
    m["text"][0] = "SN4: Market buy\nAccount: "
    source = file_with(tmp_path, [m])
    first, second = tmp_path / "without.zip", tmp_path / "with.zip"
    run(source, first, POLICY)
    report = run(source, second, POLICY, write_events(tmp_path, [event(extrinsic_index=3)]), write_quotes(tmp_path, quote_doc()))
    assert report["chain_evidence"]["unique_events"] == 1
    assert report["quoted_buy_scenarios"]["test/all"]["sum_independent_scenario_net_tao_rao"] == -16
    with ZipFile(first) as plain, ZipFile(second) as enriched:
        assert plain.read("features.jsonl") == enriched.read("features.jsonl")
        assert "chain_matches.jsonl" not in plain.namelist()
        assert json.loads(enriched.read("chain_matches.jsonl"))["status"] == "matched_supplied_event"
