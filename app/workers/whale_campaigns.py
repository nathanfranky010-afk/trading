"""Build a local, write-once whale-campaign research bundle. No service configuration."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from app.analytics.whale_tracking.campaign_evidence import ChainIndex, EVENT_SCHEMA, QuoteTape
from app.analytics.whale_tracking.campaign_study import ENTRY_SECONDS, EXIT_SECONDS, MarkSummary, MarkTape, STUDY_VERSION, behavior
from app.analytics.whale_tracking.campaigns import POLICY_VERSION, Policy, observe, threshold_regime
from app.analytics.whale_tracking.telegram_export import PARSER_VERSION, TRACKER_SENDER, read_export


def _json(record):
    return (json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False) + "\n").encode()


def _lines(bundle, name, records):
    with bundle.open(name, "w", force_zip64=True) as stream:
        for record in records:
            stream.write(_json(record))


def _features(rows, predictions, policy, channel):
    for o in rows:
        if o.status != "eligible":
            continue
        a = o.alert
        prediction = predictions.get(a.message_id)
        yield {"message_id": a.message_id, "published": a.published, "block": a.block,
               "wallet": a.wallet, "netuid": a.netuid, "segment": o.segment, "observed_side": a.side,
               "fold": policy.fold(a.published), "threshold_regime": threshold_regime(channel, a.published),
               "group": o.group, "kind": o.kind, "campaign_id": o.campaign_id, "leg": o.leg,
               "previous_id": o.previous_id, "previous_side": o.previous_side, "gap_seconds": o.gap_seconds,
               "prior_pool_tick": o.prior_pool_tick, "prior_activity": o.prior_activity,
               "same_displayed_ticket": o.same_displayed_ticket, "rotation_from_netuid": o.rotation_from_netuid,
               "side_prediction_given_arrival": prediction["fit"] if prediction else None,
               "training_turnover_cohort": prediction["training_turnover_cohort"] if prediction else None,
               "ticket_prediction_given_side_rao": prediction["ticket_given_side_rao"] if prediction else None}


def _profiles(rows):
    groups = defaultdict(Counter)
    for o in rows:
        a = o.alert
        keys = [("subnet", None, a.netuid)]
        if a.wallet:
            keys.extend([("wallet", a.wallet, None), ("wallet_subnet", a.wallet, a.netuid)])
        for key in keys:
            stats = groups[key]
            stats["source_alerts"] += 1
            if o.status != "eligible":
                continue
            stats["eligible"] += 1
            stats[o.group] += 1
            stats["buy" if a.side == "BUY" else "sell"] += 1
            if a.tao_rao is not None:
                stats["sizes"] += 1
                stats["gross"] += a.tao_rao
                stats["signed"] += a.tao_rao if a.side == "BUY" else -a.tao_rao
            stats["candidate_flips"] += o.previous_side is not None and o.previous_side != a.side
            stats["candidate_rotations_in"] += o.rotation_from_netuid is not None
    for (scope, wallet, net), s in sorted(groups.items()):
        yield {"scope": scope, "wallet": wallet, "netuid": net, "source_alerts": s["source_alerts"],
               "eligible": s["eligible"], "eligible_buys": s["buy"], "eligible_sells": s["sell"],
               "left_censored": s["left_censored"], "starts": s["start"], "follow_ups": s["follow_up"],
               "candidate_flips": s["candidate_flips"], "candidate_rotations_in": s["candidate_rotations_in"],
               "observed_sizes": s["sizes"], "known_gross_displayed_tao_rao": s["gross"] if s["sizes"] else None,
               "signed_displayed_tao_rao": s["signed"] if s["eligible"] and s["sizes"] == s["eligible"] else None}


def _coverage(export, rows):
    months, regimes, impact = defaultdict(Counter), Counter(), Counter()
    for o in rows:
        a = o.alert
        month = datetime.fromtimestamp(a.published, timezone.utc).strftime("%Y-%m") if a.published is not None else "unknown"
        months[month][a.side] += 1
        months[month]["eligible"] += o.status == "eligible"
        regimes[threshold_regime(export.channel_id, a.published)] += 1
        if a.impact_pct is None:
            impact["missing"] += 1
        elif "impact_out_of_range" in a.flags:
            impact["out_of_range"] += 1
        else:
            impact["in_range_unverified_sign"] += 1
            if abs(Decimal(a.impact_pct)) < 3:
                impact["absolute_below_3_pct"] += 1
    amounts = [a.tao_rao for a in export.alerts if a.tao_rao is not None]
    refs = Counter((a.block, a.extrinsic_index) for a in export.alerts if a.block is not None)
    return {"message_objects": export.message_objects, "duplicate_messages": export.duplicate_messages,
            "alerts": len(rows), "other": dict(Counter(x["reason"] for x in export.other)),
            "sides": dict(Counter(a.side for a in export.alerts)), "months_utc": dict(months),
            "linked_wallets": len({a.wallet for a in export.alerts if a.wallet}),
            "linked_validators": len({a.validator for a in export.alerts if a.validator}),
            "netuids": len({a.netuid for a in export.alerts}), "distinct_extrinsic_references": len(refs),
            "repeated_extrinsic_references": sum(n > 1 for n in refs.values()),
            "distinct_wallet_netuid_pairs": len({(a.wallet, a.netuid) for a in export.alerts if a.wallet}),
            "raw_known_sizes": len(amounts), "raw_known_gross_displayed_tao_rao": sum(amounts) if amounts else None,
            "regimes": dict(regimes), "impact": dict(impact), "parser_flags": dict(Counter(f for a in export.alerts for f in a.flags)),
            "eligibility": dict(Counter(o.status for o in rows)), "campaign_kinds": dict(Counter(o.kind for o in rows if o.kind))}


def _write_bundle(bundle, export, policy, chain, quotes):
    rows = observe(export.alerts, export.channel_id, policy)
    predictions, side_report = behavior(rows, policy)
    _lines(bundle, "alerts.jsonl", ({**asdict(o.alert), "research_status": o.status} for o in rows))
    _lines(bundle, "other_messages.jsonl", export.other)
    _lines(bundle, "features.jsonl", _features(rows, predictions, policy, export.channel_id))
    _lines(bundle, "profiles.jsonl", _profiles(rows))
    chain_counts = Counter()
    if chain.digest is not None:
        def matches():
            for o in rows:
                result = chain.reconcile(o.alert)
                chain_counts[result["status"]] += 1
                yield {"message_id": o.alert.message_id, **result}
        _lines(bundle, "chain_matches.jsonl", matches())
    marks = MarkTape(rows)
    mark_groups, quote_groups = defaultdict(MarkSummary), defaultdict(Counter)
    with bundle.open("outcomes.jsonl", "w", force_zip64=True) as stream:
        for o in rows:
            if o.status != "eligible" or o.alert.published < policy.validation_from:
                continue
            label = marks.outcome(o, policy)
            cost = quotes.outcome(o, chain.reconcile(o.alert), policy) if quotes else {"status": "no_quote_archive"}
            fold = policy.fold(o.alert.published)
            for stratum in ("all", o.group):
                key = f"{fold}/{stratum}"
                mark_groups[key].add(o, label)
                counts = quote_groups[key]
                counts[cost["status"]] += 1
                if cost["status"] == "quoted_counterfactual":
                    counts["total_net_tao_rao"] += cost["net_tao_rao"]
            stream.write(_json({"message_id": o.alert.message_id, "fold": fold, "group": o.group, "mark": label, "cost": cost}))
    economics = {}
    for key, counts in quote_groups.items():
        net = counts.pop("total_net_tao_rao", None)
        economics[key] = {"status_counts": dict(counts), "sum_independent_scenario_net_tao_rao": net,
                          "no_trade_net_tao_rao": 0 if counts["quoted_counterfactual"] else None}
    report = {"schema_version": STUDY_VERSION, "parser_version": PARSER_VERSION, "policy_version": POLICY_VERSION,
              "source": {"format": "telegram-desktop-single-chat", "channel_id": export.channel_id,
                         "sha256": export.sha256, "bytes": export.byte_count, "imported_at": datetime.now(timezone.utc).isoformat()},
              "policy": asdict(policy), "entry_window_seconds": ENTRY_SECONDS, "exit_window_seconds": EXIT_SECONDS,
              "execution_enabled": False, "coverage": _coverage(export, rows), "behavior": side_report,
              "chain_evidence": {"sha256": chain.digest, "schema": EVENT_SCHEMA, "unique_events": chain.count,
                                 "alert_match_status_counts": dict(chain_counts)},
              "quote_archive": {"sha256": quotes.digest, "revision": quotes.archive.dataset_revision,
                                "reference_tao_rao": quotes.archive.spec.reference_rao,
                                "extra_cost_per_leg_rao": quotes.archive.spec.extra_cost_per_leg_rao} if quotes else None,
              "price_mark_study": {k: v.report() for k, v in mark_groups.items()}, "quoted_buy_scenarios": economics}
    bundle.writestr("report.json", _json(report))
    return report


def run(source, output, policy, chain_path=None, quote_path=None):
    if output.exists() or output.is_symlink():
        raise ValueError("output already exists; choose a new bundle path")
    if quote_path and not chain_path:
        raise ValueError("quote outcomes require a finalized-event extract to identify the lifecycle")
    export = read_export(source)
    chain = ChainIndex.load(chain_path) if chain_path else ChainIndex()
    quotes = QuoteTape.load(quote_path, chain) if quote_path else None
    # Same-filesystem hard-link publication: no partial ZIP or racing overwrite.
    with NamedTemporaryFile(dir=output.parent, suffix=".zip") as temporary:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as bundle:
            report = _write_bundle(bundle, export, policy, chain, quotes)
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, output)
    return report


def _utc_date(value):
    try:
        return int(datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a UTC date YYYY-MM-DD") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path, help="original single-chat Telegram Desktop JSON")
    parser.add_argument("--output", required=True, type=Path, help="new local ZIP; never overwritten")
    parser.add_argument("--validation-from", type=_utc_date, default=Policy().validation_from, metavar="YYYY-MM-DD")
    parser.add_argument("--test-from", type=_utc_date, default=Policy().test_from, metavar="YYYY-MM-DD")
    parser.add_argument("--burst-seconds", type=int, default=Policy().burst_seconds)
    parser.add_argument("--quiet-seconds", type=int, default=Policy().quiet_seconds)
    parser.add_argument("--mark-fresh-seconds", type=int, default=Policy().mark_fresh_seconds)
    parser.add_argument("--cohort-size", type=int, default=Policy().cohort_size)
    parser.add_argument("--sender-id", default=TRACKER_SENDER, help="expected Telegram from_id, not a display name")
    parser.add_argument("--chain-events", type=Path, help="optional finalized Finney event evidence, JSONL")
    parser.add_argument("--quote-archive", type=Path, help="optional BTIS observational quant-capture archive")
    args = parser.parse_args(argv)
    try:
        policy = Policy(validation_from=args.validation_from, test_from=args.test_from, burst_seconds=args.burst_seconds,
                        quiet_seconds=args.quiet_seconds, mark_fresh_seconds=args.mark_fresh_seconds,
                        cohort_size=args.cohort_size, sender_id=args.sender_id)
        report = run(args.export, args.output, policy, args.chain_events, args.quote_archive)
    except (ValueError, OSError) as exc:
        print(f"whale-campaign research: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"output": str(args.output), "source_sha256": report["source"]["sha256"],
                      "alerts": report["coverage"]["alerts"], "eligible": report["coverage"]["eligibility"].get("eligible", 0),
                      "execution_enabled": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
