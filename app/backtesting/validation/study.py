"""Freeze a purged walk-forward experiment before opening its separate final archive."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace

from app.analytics.quant_archive import Archive
from app.analytics.quant_features import FEATURE_VERSION, factor_rows
from app.backtesting.adaptive_portfolio import REPLAY_VERSION
from app.application.score_publication import payload_checksum
from app.backtesting.adaptive_sizing import Pin
from app.backtesting.metrics import EquityPoint, measure
from app.backtesting.ranking_edge import TrialRegistry
from app.backtesting.validation.arms import CONTROLS, TRIALS, combined, start_book
from app.backtesting.validation.statistics import attribution, block_returns, bootstrap, paired_excess, ratios, selection_diagnostics
from app.backtesting.walk import Observation, require_past
from app.strategy.adaptive_portfolio import PortfolioPolicy
from app.strategy.momentum import MomentumStrategy

VERSION = "btbs-purged-portfolio-validation-v1"


@dataclass(frozen=True)
class Design:
    fold_slots: int
    embargo_slots: int
    holdout_slots: int

    def __post_init__(self):
        if not all(type(v) is int for v in (self.fold_slots, self.embargo_slots, self.holdout_slots)):
            raise ValueError("windows must be whole slots")
        if self.fold_slots < 2 or self.embargo_slots < 1 or self.holdout_slots < 2:
            raise ValueError("need at least two evaluation slots and one embargo slot")


class Replay:
    def __init__(self, archive, policy):
        self.archive, self.policy = archive, policy
        self.rows = factor_rows(archive)
        by_block = defaultdict(list)
        for block, life in self.rows:
            by_block[block].append(life)
        self.pins = {f.block: Pin.at(archive, f, self.rows, by_block[f.block], policy) for f in archive.frames}
        self.blocks = tuple(self.pins)

    def interval(self, start, stop):
        first, last = bisect_left(self.blocks, start), bisect_left(self.blocks, stop)
        return (self.pins[b] for b in self.blocks[first:last])

    def episode(self, rule, start, stop, *, delay=1, half_spread_bps=0):
        book = start_book(rule, self.policy.initial_tao_rao, self.rows, delay)
        for pin in self.interval(start, stop):
            active = replace(pin, half_spread_bps=half_spread_bps) if half_spread_bps else pin
            book.advance(active)
        book.ledger.reconcile()
        return book

    def summary(self, book, start, stop):
        step = self.archive.spec.stride_blocks
        slots = (stop - start) // step
        frames = book.frames
        complete = len(frames) == slots and bool(frames) and all(f["equity_rao"] is not None for f in frames)
        end = frames[-1]["equity_rao"] if frames and frames[-1]["block"] == stop - step else None
        path = [f["equity_rao"] for f in frames] if complete else None
        count = sum(a["status"] == "simulated_fill" for f in frames for a in f["attempts"])
        reasons = Counter(a["refusal"] for f in frames for a in f["attempts"] if a["status"] == "not_filled")
        for f in frames:
            for e in f["entries"]:
                if e["action"] == "ABSTAIN":
                    reasons.update(e.get("reasons", [e.get("reason", "unavailable")]))
        return {"expected_slots": slots, "observed_slots": len(frames), "complete_path": complete,
                "selection_eligible": bool(complete and count), "abstention_and_refusal_counts": dict(reasons),
                "simulated_fills": count, "closed": len(book.closed), "open": len(book.entry_cost),
                "realized_net_rao": book.ledger.realized_tao_rao,
                "terminal_net_rao": None if end is None else end - self.policy.initial_tao_rao,
                "max_drawdown_rao": book.observed_drawdown if complete else None}, path

    def score(self, rule, start, stop, **scenario):
        book = self.episode(rule, start, stop, **scenario)
        result, path = self.summary(book, start, stop)
        lots, groups, fills, blocked, costs, notional, closes = attribution(book, self.pins)
        pnl = [t.pnl_tao_rao for t in book.closed]
        wins, losses = [p for p in pnl if p > 0], [p for p in pnl if p < 0]
        points = tuple(EquityPoint(f["block"], f["equity_rao"]) for f in book.frames)
        perf = measure(points, tuple(book.closed), traded_tao_rao=notional)
        deltas = None if path is None else [b-a for a,b in zip(path, path[1:])]
        return {**result, "net_expectancy_closed_rao_floor": sum(pnl) // len(pnl) if pnl else None,
                "mean_net_per_slot_rao_floor": sum(deltas)//len(deltas) if deltas else None,
                "profit_factor": None if perf.profit_factor is None else str(perf.profit_factor),
                "win_rate": None if perf.win_rate is None else str(perf.win_rate),
                "average_win_rao_floor": sum(wins)//len(wins) if wins else None,
                "average_loss_rao_floor": sum(losses)//len(losses) if losses else None,
                "turnover": None if path is None or perf.turnover is None else str(perf.turnover),
                "traded_tao_rao": notional, "costs": costs, "ratios": ratios(block_returns(path)),
                "confidence_intervals": bootstrap(deltas, closes[1:]), "attribution": groups,
                "lots": lots, "fills": fills, "blocked_attempts": blocked,
                "pending_at_end": [i.evidence() for i in book.pending],
                "equity_path": [[p.block,p.equity_tao_rao] for p in points]}


class TrialBooks:
    """Advance the expanding training books only to the next permissible mark."""

    def __init__(self, replay, start):
        self.replay = replay
        self.start = self.cursor = start
        self.books = {r.name: start_book(r, replay.policy.initial_tao_rao, replay.rows, 1) for r in TRIALS}

    def through(self, stop):
        if stop < self.cursor:
            raise ValueError("training clock cannot go backwards")
        for pin in self.replay.interval(self.cursor, stop):
            for book in self.books.values():
                book.advance(pin)
        self.cursor = stop
        scores, paths = {}, {}
        for name, book in self.books.items():
            book.ledger.reconcile()
            if book.frames:
                require_past((Observation(self.start, book.frames[-1]["block"], 0),), stop)
            scores[name], paths[name] = self.replay.summary(book, self.start, stop)
        eligible = [k for k,s in scores.items() if s["selection_eligible"]]
        winner = max(eligible, key=lambda k: scores[k]["terminal_net_rao"], default=None)
        return scores, paths, winner


def freeze(dev: Archive, policy: PortfolioPolicy, design: Design, code_id: dict):
    spec = dev.spec
    step, final, first_fold = spec.stride_blocks, spec.test_from, spec.calibration_from
    if not dev.frames or dev.frames[-1].block != final - step:
        raise ValueError("development must end exactly one grid slot before the reserved holdout")
    first = dev.frames[0].block
    if first_fold <= first or (first_fold-first) % step or (final-first) % step:
        raise ValueError("fold and holdout boundaries must be on the archive grid")
    # Labels are marked-to-liquidation portfolio outcomes, not eventual sale labels.
    # The previous regime uses one more slot than the two trailing volatility windows.
    lookback = max(2 * spec.window + 1, policy.risk_lookback)
    protected_slots = lookback + design.embargo_slots
    # The registered momentum comparator, unlike the grid being tuned, reads 26
    # consecutive closes. Keep even its earliest final feature out of selection.
    final_lookback = max(lookback, MomentumStrategy().lookback - 1)
    fit_stop = final - (final_lookback + design.embargo_slots) * step  # exclusive
    data = dev.model_copy(update={"frames": tuple(f for f in dev.frames if f.block < fit_stop)})
    replay = Replay(data, policy)
    training = TrialBooks(replay, first)
    registry = TrialRegistry()
    for rule in TRIALS:
        registry.open(rule.name, asdict(rule))
    folds = []
    consistency = {"subnet": {}, "entry_regime": {}}
    width = design.fold_slots * step
    for test_start in range(first_fold, fit_stop - width + 1, width):
        cutoff = test_start - protected_slots * step
        if cutoff <= first:
            continue
        fit, _, selected = training.through(cutoff)
        fold_books = TrialBooks(replay, test_start)
        test, _, _ = fold_books.through(test_start + width)
        attributed = {}
        if selected is not None and test[selected]["complete_path"]:
            _, attributed, *_ = attribution(fold_books.books[selected], replay.pins)
            for dimension, observed in consistency.items():
                for group, bucket in attributed[dimension].items():
                    # No position in this group is not a flat sample of its returns.
                    observed.setdefault(group, []).append({"test_first": test_start, "net_pnl_rao": bucket["net_pnl_rao"]})
        folds.append({"train_first": first, "last_train_mark": cutoff-step, "first_test_feature": test_start-lookback*step,
                      "test_first": test_start, "test_last": test_start+width-step, "training": fit, "chosen": selected,
                      "out_of_fold": test, "chosen_out_of_fold": None if selected is None else test[selected],
                      "chosen_attribution": attributed})
    final_scores, paths, winner = training.through(max(first, fit_stop))
    if not any(f["chosen_out_of_fold"] and f["chosen_out_of_fold"]["complete_path"] for f in folds):
        winner = None
    for rule in TRIALS:
        nets = [f["out_of_fold"][rule.name]["terminal_net_rao"] for f in folds if f["out_of_fold"][rule.name]["complete_path"]]
        registry.record(rule.name, {"parameters": asdict(rule), "final_fit": final_scores[rule.name], "complete_folds": len(nets),
                                    "positive_folds": sum(p > 0 for p in nets), "fold_net_rao": nets})
    selected = next((r for r in TRIALS if r.name == winner), None)
    k = selected.votes if selected else 2  # fixed report-only comparator when fitting was insufficient
    compared = [r.name for r in (*CONTROLS, combined(k, False), combined(k, True))]
    return {"version": VERSION, "phase": "frozen_development", "execution_enabled": False, "promotion": False,
            "dataset_revision": dev.dataset_revision, "network": dev.network, "data_kind": dev.data_kind,
            "development_sha256": payload_checksum(dev.model_dump_json()), "code": code_id,
            "policy_sha256": payload_checksum(policy.model_dump_json()),
            "feature_version": FEATURE_VERSION, "replay_version": REPLAY_VERSION,
            "design": asdict(design), "policy": policy.model_dump(mode="json"), "study_spec": spec.model_dump(mode="json"),
            "lookback_purge_slots": lookback, "final_lookback_purge_slots": final_lookback,
            "first_holdout_feature": final-final_lookback*step,
            "last_selection_mark": fit_stop-step, "folds": folds, "trials": registry.rows,
            "out_of_fold_consistency": consistency,
            "status": "frozen" if winner else "insufficient", "chosen": winner, "comparators": compared,
            "selection_diagnostics": selection_diagnostics(paths, winner),
            "holdout_first": final, "holdout_last": final+(design.holdout_slots-1)*step,
            "stress_scenarios": {"two_slot_delay": {"delay": 2}, "wider_spread": {"half_spread_bps": 25}}}


def holdout(manifest, development: Archive, load_future, code_id: dict):
    """Validate the freeze before calling the only function allowed to open future data."""
    if manifest.get("version") != VERSION or manifest.get("phase") != "frozen_development" or manifest.get("code") != code_id:
        raise ValueError("validation version or implementation differs from the freeze")
    if payload_checksum(development.model_dump_json()) != manifest["development_sha256"]:
        raise ValueError("development archive differs from the freeze")
    try:
        design = Design(**manifest["design"])
        policy = PortfolioPolicy.model_validate_json(json.dumps(manifest["policy"]))
        start, last = manifest["holdout_first"], manifest["holdout_last"]
        selected = manifest["chosen"]
    except (KeyError, TypeError) as exc:
        raise ValueError("invalid frozen experiment contract") from exc
    rules = {r.name: r for r in (*CONTROLS, *TRIALS)}
    if selected is not None and selected not in {r.name for r in TRIALS}:
        raise ValueError("unknown frozen trial")
    votes = rules[selected].votes if selected is not None else 2
    comparisons = [r.name for r in (*CONTROLS, combined(votes, False), combined(votes, True))]
    if (manifest.get("comparators") != comparisons or payload_checksum(policy.model_dump_json()) != manifest.get("policy_sha256")
            or start != development.spec.test_from or last != start + (design.holdout_slots-1)*development.spec.stride_blocks):
        raise ValueError("inconsistent frozen experiment contract")
    future = load_future()
    for field in ("network", "dataset_revision", "data_kind", "schema_version", "spec"):
        if getattr(development, field) != getattr(future, field):
            raise ValueError(f"holdout archive differs in {field}")
    if not future.frames or future.frames[0].block != start or future.frames[-1].block != last:
        raise ValueError("holdout must contain only the predeclared interval, including both endpoints")
    new_links = [link for link in future.links if link not in development.links]
    if any(link.available_block < start or link.available_at <= development.frames[-1].decision_at for link in new_links):
        raise ValueError("holdout cannot backdate new entity evidence into development")
    full = Archive(**{**dict(development), "frames": development.frames + future.frames,
                      "links": development.links + tuple(new_links)})
    replay = Replay(full, policy)
    stop = last + full.spec.stride_blocks
    arms = {name: replay.score(rules[name], start, stop) for name in manifest["comparators"]}
    stress = {}
    paired = {}
    if selected is not None:
        paired = {name: paired_excess(arms[selected], a) for name,a in arms.items() if name != selected}
        for name, scenario in manifest["stress_scenarios"].items():
            stress[name] = replay.score(rules[selected], start, stop, **scenario)
    return {"version": VERSION, "phase": "final_holdout", "execution_enabled": False, "promotion": False,
            "dataset_revision": full.dataset_revision, "data_kind": full.data_kind, "code": code_id,
            "development_sha256": manifest["development_sha256"], "holdout_sha256": payload_checksum(future.model_dump_json()),
            "holdout_first": start, "holdout_last": last, "chosen_before_holdout": selected,
            "arms": arms, "selected_execution_sensitivities": stress, "paired_excess_vs_comparator": paired}
