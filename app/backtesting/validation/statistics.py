"""Inference on chronological, fully priced research paths. Monetary outputs are whole rao."""

from collections import Counter
from fractions import Fraction
from math import ceil, floor, sqrt
from statistics import correlation

from app.backtesting.montecarlo import block_paths
from app.backtesting.multiple_testing import (
    deflated_sharpe, probability_of_overfitting, sample_kurtosis, sample_skew, sharpe_ratio,
)

BLOCK_SLOTS = 3
MIN_RATIO_BLOCKS = 16
BOOTSTRAP_DRAWS = 999
SEED = 73591


def interval(values):
    ordered = sorted(values)
    last = len(ordered) - 1
    return [floor(ordered[last // 40]), ceil(ordered[(39 * last + 39) // 40])]


def bootstrap(deltas, closes=None):
    """Draw contiguous slot blocks, resampling the trade-count denominator with its cash P&L."""
    result = {"level": "0.95", "block_slots": BLOCK_SLOTS, "draws": BOOTSTRAP_DRAWS, "seed": SEED,
              "mean_net_per_slot_rao": None, "mean_net_per_closed_trade_rao": None}
    if deltas is None or len(deltas) < 8 * BLOCK_SLOTS:
        return {**result, "reason": "need_eight_complete_blocks"}
    paths = block_paths(tuple(range(len(deltas))), draws=BOOTSTRAP_DRAWS, seed=SEED, block_length=BLOCK_SLOTS)
    means, trade_means = [], []
    for path in paths:
        means.append(Fraction(sum(deltas[i] for i in path), len(path)))
        if closes is not None:
            n = sum(closes[i][0] for i in path)
            if n:
                trade_means.append(Fraction(sum(closes[i][1] for i in path), n))
    result["mean_net_per_slot_rao"] = interval(means)
    if closes is None:
        return result
    if sum(n for n, _ in closes) >= 8 and len(trade_means) == BOOTSTRAP_DRAWS:
        result["mean_net_per_closed_trade_rao"] = interval(trade_means)
    else:
        result["trade_interval_reason"] = "too_few_closures_or_empty_resamples"
    return result


def paired_excess(selected, comparator):
    if not selected["complete_path"] or not comparator["complete_path"]:
        return {"mean_net_excess_per_slot_rao_floor": None, "ci95_rao": None, "reason": "incomplete_path"}
    left, right = selected["equity_path"], comparator["equity_path"]
    if [b for b,_ in left] != [b for b,_ in right]:
        raise ValueError("baseline timestamps are not aligned")
    difference = [a-b for (_,a),(_,b) in zip(left, right)]
    deltas = [b-a for a,b in zip(difference, difference[1:])]
    ci = bootstrap(deltas)
    return {"mean_net_excess_per_slot_rao_floor": sum(deltas)//len(deltas) if deltas else None,
            "ci95_rao": ci["mean_net_per_slot_rao"], "reason": ci.get("reason")}


def block_returns(equities):
    """Non-overlapping equal-length block returns. Ignore only a final partial block for ratios."""
    if equities is None:
        return ()
    return tuple(float(Fraction(equities[j] - equities[j-BLOCK_SLOTS], equities[j-BLOCK_SLOTS]))
                 for j in range(BLOCK_SLOTS, len(equities), BLOCK_SLOTS))


def ratios(values):
    result = {"return_block_slots": BLOCK_SLOTS, "observations": len(values), "sharpe": None, "sortino": None}
    if len(values) < MIN_RATIO_BLOCKS or min(sum(v > 0 for v in values), sum(v < 0 for v in values)) < 2:
        return {**result, "reason": "insufficient_two_sided_block_returns"}
    if len(set(values[:-1])) < 2 or len(set(values[1:])) < 2:
        return {**result, "reason": "degenerate_block_returns"}
    rho = correlation(values[:-1], values[1:])
    if abs(rho) > 2 / sqrt(len(values)):
        return {**result, "reason": "serial_dependence", "lag_one": rho}
    downside = sqrt(sum(min(v, 0)**2 for v in values) / len(values))
    return {**result, "sharpe": sharpe_ratio(values), "sortino": sum(values) / len(values) / downside, "lag_one": rho}


def selection_diagnostics(paths, winner):
    """Development only: PBO uses the actual net-P&L selection metric, not a different ranking."""
    result = {"n_trials": len(paths), "dsr": None, "pbo": None}
    if winner is None or any(e is None for e in paths.values()):
        return {**result, "reason": "no_winner_or_incomplete_matrix"}
    deltas = tuple(tuple(b-a for a,b in zip(e, e[1:])) for e in paths.values())
    # Keep every trial in the registry. Identical return paths must not get
    # additional votes when calculating the median out-of-sample rank.
    distinct = tuple(dict.fromkeys(deltas))
    result["distinct_pnl_paths"] = len(distinct)
    if len(distinct) < 4 or min(map(len, deltas)) < 16 or len({len(v) for v in deltas}) != 1:
        return {**result, "reason": "insufficient_distinct_aligned_trials"}
    if any(not any(d) for d in distinct):
        return {**result, "reason": "flat_trial_cannot_establish_comparable_selection"}
    result["pbo"] = probability_of_overfitting(distinct, metric="net_pnl", require_all_splits=True)
    result["pbo_splits"] = 6
    returns = {name: block_returns(e) for name, e in paths.items()}
    sharpe = ratios(returns[winner])["sharpe"]
    trial_sharpes = tuple(sharpe_ratio(r) for r in dict.fromkeys(returns.values()))
    if sharpe is None or None in trial_sharpes or len(set(trial_sharpes)) < 2:
        return {**result, "dsr_reason": "insufficient_or_dependent_returns_or_trial_dispersion"}
    r = returns[winner]
    result["dsr"] = deflated_sharpe(sharpe, n_trials=len(paths), sample_length=len(r), skew=sample_skew(r),
                                    kurtosis=sample_kurtosis(r), trial_sharpes=trial_sharpes)
    return result


def attribution(book, pins):
    """Partition lot P&L by entry-time evidence; unlike alpha units, TAO P&L can be summed."""
    open_lots, lots, fills, blocked = {}, [], [], []
    fees_tao = external = spread = slippage = traded = 0
    fees_alpha = Counter()
    closes = []
    frames_by_block = {f["block"]: f for f in book.frames}
    for frame in book.frames:
        n_closed = closed_net = 0
        for attempt in frame["attempts"]:
            if attempt["status"] != "simulated_fill":
                blocked.append(attempt)
                continue
            life, q = attempt["lifecycle_id"], attempt["receipt"]
            evidence = {k: v for k,v in attempt.items() if k != "fill_risk_check"}
            fills.append(evidence)
            external += q["non_swap_cost_tao_rao"]
            spread += q.get("modeled_spread_tao_rao", 0)
            slippage += q["slippage_tao_rao"]
            if attempt["side"] == "BUY":
                reverse = attempt["fill_risk_check"]["full_exit"]
                evidence["same_pin_full_reverse_quote"] = reverse
                evidence["observed_round_trip_drag_tao_rao"] = q["input_rao"] - reverse["output_rao"]
                fees_tao += q["fee_rao"]
                traded += q["input_rao"]
                pin = pins[attempt["decision_block"]]
                read = pin.readings[life]
                decision = frames_by_block[pin.frame.block]
                record = next(e for e in decision["entries"] if e["lifecycle_id"] == life)
                factors = record.get("positive_factors") or ["not_decomposed"]
                open_lots[life] = {"lifecycle_id": life, "netuid": read.row.capture.netuid,
                                   "decision_block": pin.frame.block, "entry_block": frame["block"],
                                   "regime": read.regime["trend"] or "unknown", "factors": sorted(factors),
                                   "debit_rao": -attempt["cash_delta_rao"]}
            else:
                traded += q["output_rao"]
                fees_alpha[str(life)] += q["fee_rao"]
                pnl = attempt["closed_net_pnl_rao"]
                n_closed += 1
                closed_net += pnl
                lots.append({**open_lots.pop(life), "exit_block": frame["block"], "pnl_rao": pnl})
        closes.append((n_closed, closed_net))
    for life, lot in open_lots.items():
        value = book.frames[-1]["liquidation_values_rao"][life]
        lots.append({**lot, "exit_block": None, "pnl_rao": None if value is None else value - lot["debit_rao"]})
    buckets = {dim: {} for dim in ("subnet", "entry_regime", "entry_factor")}
    for lot in lots:
        groups = (("subnet", [f"{lot['netuid']}:{lot['lifecycle_id']}"]), ("entry_regime", [lot["regime"]]),
                  ("entry_factor", lot["factors"]))
        for dim, names in groups:
            pnl = lot["pnl_rao"]
            # Assign any indivisible rao in sorted order; each dimension reconciles separately.
            base, rem = divmod(pnl, len(names)) if pnl is not None else (None, 0)
            for i, name in enumerate(names):
                bucket = buckets[dim].setdefault(name, {"lots": 0, "closed": 0, "winning_closed": 0, "net_pnl_rao": 0})
                bucket["lots"] += 1
                if lot["exit_block"] is not None:
                    bucket["closed"] += 1
                    bucket["winning_closed"] += pnl > 0
                if base is None or bucket["net_pnl_rao"] is None:
                    bucket["net_pnl_rao"] = None
                else:
                    bucket["net_pnl_rao"] += base + (i < rem)
    costs = {"buy_fee_tao_rao": fees_tao, "sell_fee_alpha_rao_by_lifecycle": dict(fees_alpha),
             "external_tao_rao": external, "modeled_spread_tao_rao": spread, "slippage_tao_rao": slippage}
    return lots, buckets, fills, blocked, costs, traded, closes
