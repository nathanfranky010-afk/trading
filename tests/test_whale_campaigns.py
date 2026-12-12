"""Regression tests for the actual Telegram formats, causal grouping and frozen models."""

import hashlib
import json
from dataclasses import replace
from zipfile import ZipFile

import pytest

from app.analytics.whale_tracking.campaign_study import MarkSummary, MarkTape, behavior
from app.analytics.whale_tracking.campaigns import Policy, observe, threshold_regime
from app.analytics.whale_tracking.telegram_export import Alert, TRACKER_CHANNEL, TRACKER_SENDER, parse_alert, read_export
from app.workers import whale_campaigns

WALLET = "5" + "A" * 47
OTHER = "5" + "B" * 47
POLICY = Policy(validation_from=100000, test_from=200000)


def msg(mid=1, stamp=1200):
    return {"id": mid, "type": "message", "date_unixtime": str(stamp), "from_id": TRACKER_SENDER,
            "text": ["🟥🖥️ SN 77: \nSubnet name set: RESERVED sell\nAccount: ",
                     {"type": "text_link", "text": "short", "href": f"https://taostats.io/account/{WALLET}"},
                     "\nValidator: ", {"text": "alias", "href": f"https://taostats.io/validators/{OTHER}"},
                     "\n15.18Kα ⇄ 1.234567891K𝞃 ($400)\nPrice per alpha: 0.01234𝞃 ($3) | Fee: 0.05%\n",
                     "Impact: −3.21% | ", {"text": "TX", "href": f"https://taostats.io/extrinsic/{mid}-0003"},
                     "\nPrice: 0.01230𝞃 | 1h: +90%\nPool: 100𝞃 vs 2Kα"]}


def alert(mid, stamp, block=None, side="BUY", **changes):
    a = Alert(mid, stamp, False, None, TRACKER_SENDER, False, 4, "Subnet", side, WALLET, None,
              mid if block is None else block, 2, 50, 100, None, None, None, ())
    return replace(a, **changes)


def file_with(tmp_path, messages, channel=TRACKER_CHANNEL):
    path = tmp_path / "export.json"
    path.write_text(json.dumps({"messages": messages, "id": channel}, ensure_ascii=False))
    return path


def test_streams_rich_links_exact_integer_rao_and_hash_with_root_id_last(tmp_path):
    m = msg()
    m["padding"] = "λ" * 70000  # cross UTF-8 and scanner chunk boundaries
    source = file_with(tmp_path, [m, dict(reversed(list(m.items()))), {"id": 2, "text": "other"}, {}])
    data = read_export(source)
    assert data.sha256 == hashlib.sha256(source.read_bytes()).hexdigest()
    assert data.byte_count == source.stat().st_size and data.channel_id == TRACKER_CHANNEL
    assert (data.message_objects, data.duplicate_messages, len(data.alerts)) == (4, 1, 1)
    assert [r["reason"] for r in data.other] == ["not_alert", "invalid_message_id"]
    a = data.alerts[0]
    assert (a.label, a.side, a.wallet, a.validator, a.block, a.extrinsic_index) == (
        "Subnet name set: RESERVED", "SELL", WALLET, OTHER, 1, 3)
    assert (a.alpha_rao, a.tao_rao, a.trade_price_rao, a.pool_price_rao) == (15180000000000, 1234567891000, 12340000, 12300000)
    assert a.impact_pct == "-3.21" and not a.flags


@pytest.mark.parametrize("heading", ["🟩🖥️ SN38: ChronoLLM buy 🥪😵", "🟩buy 🖥️ SN38: ChronoLLM"])
def test_real_sandwich_and_prefix_directions_and_modern_explorer(heading):
    m = {"text": heading + "\nAcc: ignored\n2α ⇄ 9,007,199.254740993𝞃\nPrice: 1𝞃 ($3)\n+0%"}
    m["text_entities"] = [{"type": "text_link", "text": "display", "href": f"https://taomarketcap.com/coldkey/{WALLET}"},
                          {"type": "text_link", "text": "TX", "href": "https://taomarketcap.com/extrinsics/987-0012"}]
    a, reason = parse_alert(m, 4)
    assert reason is None and (a.netuid, a.label, a.side) == (38, "ChronoLLM", "BUY")
    assert a.tao_rao == 9007199254740993 and a.pool_price_rao is None
    assert (a.impact_pct, a.block, a.extrinsic_index) == ("+0", 987, 12)


def test_inexact_and_missing_are_not_zero_or_unrelated_fee_or_history():
    m = msg()
    m["text"] = ["SN4: Name sell\nAcc: x\n2α ⇄ 0.0000000001𝞃\nPrice: 2𝞃 ($3) | Fee: 9%\nPool: 1%"]
    m["text_entities"] = [{"text": "x", "href": f"https://taostats.io.evil.example/account/{WALLET}"}]
    a, _ = parse_alert(m, 9)
    assert a.alpha_rao == 2_000_000_000 and a.tao_rao is None and a.impact_pct is None and a.wallet is None
    assert "missing_or_inexact_swap" in a.flags and a.pool_price_rao is None
    m["text"] += ["\nImpact: -1,200.5%"]
    a, _ = parse_alert(m, 9)
    assert a.impact_pct == "-1200.5" and "impact_out_of_range" in a.flags
    m["text_entities"] = [{"text": "alias", "href": f"https://taostats.io/account/{w}"} for w in (WALLET, OTHER)]
    assert "ambiguous_wallet" in parse_alert(m, 9)[0].flags


@pytest.mark.parametrize("raw", ['{"id":1,"messages":[', '{"id":1,"messages":[],}', '{"id":1,"messages":[{},]}',
                                 '{"id":1,"messages":[],"messages":[]}', '{"chats":{"list":[]}}', '{"id":1,"messages":[]} []'])
def test_invalid_or_wrong_export_is_rejected_without_partial_publication(tmp_path, raw):
    source = tmp_path / "invalid"
    source.write_text(raw)
    with pytest.raises(ValueError):
        read_export(source)


def test_conflicting_duplicate_message_fails_closed(tmp_path):
    with pytest.raises(ValueError, match="conflicting revisions"):
        read_export(file_with(tmp_path, [msg(), msg(stamp=1201)]))


def test_plain_link_entities_and_conflicting_price_panels_are_not_guessed():
    m = {"text": "SN4: Subnet buy\nPrice: 1𝞃 | 1h: +3%\nPrice: 2𝞃 | 1h: +6%\n2α ⇄ 1𝞃\n2α ⇄ 3𝞃",
         "text_entities": [{"type": "link", "text": f"https://taostats.io/account/{WALLET}"}]}
    a, _ = parse_alert(m, 4)
    assert a.wallet == WALLET and a.pool_price_rao is None and a.has_pool_panel
    assert a.tao_rao is None and {"ambiguous_pool_price", "ambiguous_swap"} <= set(a.flags)
    broken, _ = parse_alert({"text": "SN4: Subnet buy\nPrice: NaN𝞃 | 1h: +5%"}, 5)
    assert broken.pool_price_rao is None and broken.has_pool_panel and "invalid_pool_price" in broken.flags
    events = [alert(1, 220000), alert(2, 220060, flags=a.flags), alert(3, 220080, pool_price_rao=100),
              alert(4, 223600, pool_price_rao=110)]
    rows = observe(events, 19, POLICY)
    assert MarkTape(rows).outcome(rows[0], POLICY)["status"] == "entry_ambiguous_or_changed_market"


def test_campaign_window_edges_left_censoring_and_direction_flip():
    rows = observe([alert(1, 5), alert(2, 605), alert(3, 1206), alert(4, 1207, side="SELL"),
                    alert(5, 87607)], 19, POLICY)
    assert [o.kind for o in rows] == ["first_seen", "continuation", "new_burst", "direction_change", "quiet_return"]
    assert [o.group for o in rows] == ["left_censored", "follow_up", "start", "start", "start"]
    assert rows[1].campaign_id == "19:1" and rows[1].leg == 2 and rows[1].same_displayed_ticket
    assert rows[4].previous_side == "SELL" and rows[4].gap_seconds == 86400
    assert threshold_regime(TRACKER_CHANNEL, 1740404102) == "announced_5pct"
    assert threshold_regime(TRACKER_CHANNEL, 1740404103) == "announced_3pct"
    assert threshold_regime(19, 1740404103) == "unknown"


def test_same_second_distinct_wallets_are_not_history_and_repeats_do_not_erase_the_past():
    initial = [alert(1, 100, pool_price_rao=20), alert(2, 101, pool_price_rao=22)]
    extra = [alert(3, 102, 2), alert(4, 103, 4), alert(5, 103, 5, side="SELL"),
             alert(6, 104, 6), alert(7, 104, 6, wallet=OTHER), alert(8, 105, 5, side="SELL"),
             alert(9, 106, 9, label="New Lifecycle")]
    short = observe(initial, 1, POLICY)
    rows = observe(initial + extra, 1, POLICY)
    assert rows[:len(short)] == short
    assert [o.status for o in rows[2:5]] == ["repeat_leg_reference", "simultaneous_wallet_subnet", "simultaneous_wallet_subnet"]
    assert rows[5].kind == "after_ambiguity" and rows[6].previous_id is None
    assert rows[7].status == "repeat_leg_reference" and rows[8].kind == "first_seen"
    assert rows[8].prior_pool_tick is None and rows[8].segment != rows[5].segment


def test_forwarded_edited_bad_identity_and_reordered_chain_abstain_without_backdating_price():
    rows = observe([alert(1, 99, 20), alert(2, 100, 21, edited=True, edited_at=500, pool_price_rao=100),
                    alert(3, 101, forwarded=True), alert(4, 102, sender_id="impostor"),
                    alert(5, 103, 19), alert(6, 104, wallet=None), alert(7, None), alert(8, 106, 22)], 1, POLICY)
    result = {o.alert.message_id: o for o in rows}
    assert [result[i].status for i in range(2, 8)] == [
        "edited_original_unavailable", "untrusted_sender_or_forward", "untrusted_sender_or_forward",
        "nonadvancing_subnet_block", "unresolved_identity", "unknown_publication_time"]
    assert result[8].previous_id == 1 and result[8].prior_pool_tick is None


def test_late_intervening_leg_breaks_history_and_cross_market_rotation_cannot_rewind():
    events = [alert(1, 100, 10), alert(2, 101, 50, wallet=OTHER), alert(3, 102, 40, side="SELL"),
              alert(4, 103, 60), alert(5, 104, 90, netuid=8, side="SELL"),
              alert(6, 105, 65, netuid=9, side="SELL"), alert(7, 106, 75, netuid=10)]
    rows = observe(events, 1, POLICY)
    assert rows[2].status == "nonadvancing_subnet_block"
    assert rows[3].kind == "after_ambiguity" and rows[3].previous_id is None
    assert rows[6].rotation_from_netuid is None


def test_unknown_name_breaks_even_a_return_to_the_identical_subnet_label():
    rows = observe([alert(1, 100), alert(2, 101, label="Unknown"), alert(3, 102)], 1, POLICY)
    assert rows[1].status == "unknown_subnet_label" and rows[2].kind == "first_seen"
    assert rows[2].segment != rows[0].segment


def test_point_in_time_ticks_flows_and_rotation_never_use_target_or_tied_peers():
    rows = observe([alert(1, 1, pool_price_rao=20), alert(2, 86200, side="SELL", pool_price_rao=25, tao_rao=30),
                    alert(3, 86300, wallet=OTHER, pool_price_rao=26, tao_rao=10),
                    alert(4, 86401, pool_price_rao=1, tao_rao=None), alert(5, 86401, wallet=OTHER),
                    alert(6, 86402, netuid=2), alert(7, 90000, side="SELL"), alert(8, 90001, netuid=2)], 1, POLICY)
    first, other = rows[3], rows[4]
    assert first.prior_pool_tick == other.prior_pool_tick == 1
    assert first.prior_activity["wallet_net_displayed_tao_rao"] == 70
    assert first.prior_activity["subnet_net_displayed_tao_rao"] == other.prior_activity["subnet_net_displayed_tao_rao"] == 80
    assert rows[6].prior_activity["subnet_net_displayed_tao_rao"] is None
    assert rows[6].prior_activity["missing_subnet_sizes"] == 1
    assert rows[7].rotation_from_netuid == 4 and rows[5].rotation_from_netuid is None
    stale = observe([alert(1, 1, pool_price_rao=30), alert(2, 2, pool_price_rao=35), alert(3, 21603)], 1, POLICY)
    assert stale[-1].prior_pool_tick is None


def test_frozen_training_cohort_size_baselines_and_prefix_invariance():
    train = [alert(i, 90000 + i, 100 + i, tao_rao=37) for i in range(1, 12)]
    val, target = alert(20, 120000, 200, side="SELL"), alert(21, 220000, 210, side="SELL", wallet=OTHER, tao_rao=10**21)
    policy = replace(POLICY, cohort_size=1)
    def score(events):
        return behavior(observe(events, 1, policy), policy)
    preds, report = score(train + [val, target])
    assert report["training_eligible"] == 11 and report["expanding_training_eligible"] == 12
    assert [w["wallet"] for w in report["training_turnover_cohort"]] == [WALLET]
    assert not preds[21]["training_turnover_cohort"] and preds[20]["ticket_given_side_rao"]["wallet"] is None
    assert preds[21]["fit"] == score(train + [val, replace(target, side="BUY", tao_rao=1, pool_price_rao=99)])[0][21]["fit"]
    assert preds[20] == score(train + [val, target, alert(22, 220001, 220)])[0][20]
    changed = score(train + [replace(val, side="BUY"), target])[0][21]["fit"]
    assert preds[21]["fit"]["train_only"] == changed["train_only"]
    assert preds[21]["fit"]["train_plus_validation"] != changed["train_plus_validation"]


def test_delayed_marks_require_first_unambiguous_positive_price_in_window_and_same_fold():
    t = 220000
    events = [alert(1, t, trade_price_rao=10), alert(2, t + 59, pool_price_rao=1000),
              alert(3, t + 60, pool_price_rao=100), alert(4, t + 3600, pool_price_rao=110)]
    def outcome(items, policy=POLICY):
        rows = observe(items, 19, policy)
        return MarkTape(rows).outcome(rows[0], policy)
    assert outcome(events)["entry_message_id"] == 3
    assert outcome(events)["market_log_bps"] == pytest.approx(953.101798)
    assert outcome([events[0], events[1], events[3]])["status"] == "entry_no_mark_in_window"
    assert outcome(events + [alert(5, t + 60, 3, wallet=OTHER, pool_price_rao=101)])["status"] == "entry_ambiguous_or_changed_market"
    assert outcome(events[:-1] + [replace(events[-1], label="Other subnet")])["status"] == "exit_ambiguous_or_changed_market"
    assert outcome(events, replace(POLICY, test_from=t+3000))["status"] == "nonadvancing_or_cross_split"


def test_mark_contrasts_weight_subnet_days_equally_not_vote_counts():
    s = MarkSummary()
    for i, (day, side, price_move) in enumerate([(1, "BUY", 30), (1, "BUY", 30), (1, "SELL", 10),
                                                   (10, "BUY", 0), (10, "SELL", 10), (11, "BUY", 500)]):
        o = observe([alert(i+1, day*86400, side=side)], 1, POLICY)[0]
        o.segment = 1
        s.add(o, {"status": "marked_not_filled", "market_log_bps": price_move, "signed_log_bps": price_move if side=="BUY" else -price_move})
    report = s.report()
    assert report["marked"] == 6 and report["matched_subnet_segment_days"] == 2
    assert report["buy_minus_sell_log_bps"] == 5 and report["matched_weekly_95"] == [-10, 20]


def test_cli_bundle_is_read_only_write_once_and_separates_outcomes(tmp_path, monkeypatch, capsys):
    messages = [msg(1, 50), msg(2, 100000), msg(3, 200000)]
    for m in messages:
        m["text"][0] = "SN77: Subnet sell\nAccount: "
    source = file_with(tmp_path, [*messages, {"id": 6, "text": "private other text"}])
    before = source.read_bytes()
    bundle = tmp_path / "study.zip"
    monkeypatch.setenv("BTIS_DATABASE_URL", "never-open-this")
    args = [str(source), "--output", str(bundle), "--validation-from", "1970-01-02", "--test-from", "1970-01-03"]
    assert whale_campaigns.main(args) == 0
    with ZipFile(bundle) as z:
        assert z.testzip() is None
        report = json.loads(z.read("report.json"))
        assert report["execution_enabled"] is False and report["coverage"]["alerts"] == 3
        assert report["quote_archive"] is None and report["chain_evidence"]["sha256"] is None
        assert report["quoted_buy_scenarios"]["test/all"]["sum_independent_scenario_net_tao_rao"] is None
        assert len(z.read("outcomes.jsonl").splitlines()) == 2 and b"market_log_bps" not in z.read("features.jsonl")
        assert b"private other text" not in z.read("other_messages.jsonl")
    zipped = bundle.read_bytes()
    assert whale_campaigns.main(args) == 2 and "already exists" in capsys.readouterr().err
    assert bundle.read_bytes() == zipped and source.read_bytes() == before
