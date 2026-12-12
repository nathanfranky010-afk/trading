"""Predict alert side conditional on arrival, then score future marks separately."""

from __future__ import annotations

import math
import random
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import groupby
from statistics import median_low

from app.analytics.whale_tracking.campaigns import Observation, Policy

STUDY_VERSION = "btis-campaign-study-v1"
ENTRY_SECONDS = (60, 900)
EXIT_SECONDS = (3600, 5400)


def _lag(o, policy):
    gap = o.gap_seconds
    if gap is None:
        return None
    if gap <= policy.burst_seconds:
        bucket = "burst"
    elif gap >= policy.quiet_seconds:
        bucket = "quiet"
    else:
        bucket = "intermediate"
    return o.previous_side, bucket


class SideModel:
    """Smoothed frequencies. No current direction, size, impact or mark in predictors."""

    def __init__(self, policy):
        self.policy = policy
        self.counts = defaultdict(lambda: [0, 0])  # [buys, all]

    def _keys(self, o):
        pair = (o.alert.wallet, o.alert.netuid, o.segment)
        lag = _lag(o, self.policy)
        return [("global",), ("wallet", o.alert.wallet), ("pair", pair),
                ("lag", lag), ("pair_lag", pair, lag), ("tick", lag, o.prior_pool_tick)]

    def learn(self, o):
        for key in self._keys(o):
            entry = self.counts[key]
            entry[0] += o.alert.side == "BUY"
            entry[1] += 1

    def _rate(self, key, prior, strength):
        buys, n = self.counts.get(key, (0, 0))
        return (buys + strength * prior) / (n + strength)

    def predict(self, o):
        pop, wallet, pair, lag, personal, tick = self._keys(o)
        global_p = self._rate(pop, .5, 2)
        mix = self._rate(pair, self._rate(wallet, global_p, 20), 10)
        lag_p = self._rate(lag, global_p, 20)
        history = self._rate(personal, (mix + lag_p) / 2, 10)
        tick_p = self._rate(tick, lag_p, 20) if o.prior_pool_tick is not None else lag_p
        return {"global": global_p, "wallet_pair": mix, "campaign_history": history,
                "history_plus_tick": self._rate(personal, (mix + tick_p) / 2, 10)}


def _week(stamp):
    return (stamp + 3 * 86400) // 604800  # Monday 00:00 UTC


def _weekly_interval(weeks):
    """Resample whole observed weeks, not individual correlated alerts."""
    values = list(weeks.values())
    if len(values) < 2:
        return None
    rng = random.Random(72026)
    samples = []
    for _ in range(999):
        draws = rng.choices(values, k=len(values))
        samples.append(sum(v[0] for v in draws) / sum(v[1] for v in draws))
    samples.sort()
    return [samples[24], samples[974]]


@dataclass
class _Scores:
    n: int = 0
    correct: Counter = field(default_factory=Counter)
    loss: Counter = field(default_factory=Counter)
    weeks: dict = field(default_factory=lambda: defaultdict(lambda: [0., 0]))
    wallets: set = field(default_factory=set)

    def add(self, o, probabilities):
        self.n += 1
        self.wallets.add(o.alert.wallet)
        buy = o.alert.side == "BUY"
        losses = {}
        for name, p in probabilities.items():
            losses[name] = -math.log(p if buy else 1 - p)
            self.loss[name] += losses[name]
            self.correct[name] += (p >= .5) == buy
        wk = self.weeks[_week(o.alert.published)]
        wk[0] += losses["wallet_pair"] - losses["history_plus_tick"]
        wk[1] += 1

    def report(self):
        return {"n": self.n, "wallets": len(self.wallets), "models": {k: {"accuracy": self.correct[k] / self.n, "log_loss": v / self.n}
                                        for k, v in self.loss.items()},
                "gain_vs_wallet_pair_weekly_95": _weekly_interval(self.weeks)}


def behavior(rows: list[Observation], policy: Policy):
    frozen = SideModel(policy)
    expanding = SideModel(policy)
    turnover = Counter()
    tickets = defaultdict(list)
    side_tickets = defaultdict(list)
    for o in rows:
        if o.status != "eligible" or o.alert.published >= policy.test_from:
            continue
        expanding.learn(o)
        if o.alert.published < policy.validation_from:
            frozen.learn(o)
            if o.alert.tao_rao is not None and o.alert.tao_rao > 0:
                turnover[o.alert.wallet] += o.alert.tao_rao
                tickets[o.alert.wallet, o.alert.side].append(o.alert.tao_rao)
                side_tickets[o.alert.side].append(o.alert.tao_rao)
    cohort = sorted(turnover, key=lambda w: (-turnover[w], w))[:policy.cohort_size]
    large = set(cohort)
    personal_ticket = {k: median_low(v) for k, v in tickets.items() if len(v) >= 10}
    pooled_ticket = {k: median_low(v) for k, v in side_tickets.items()}
    ticket_errors, cohort_wallets, quiet_ticks = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    scored, scores, transitions = {}, defaultdict(_Scores), defaultdict(Counter)
    for o in rows:
        if o.status != "eligible":
            continue
        fold = policy.fold(o.alert.published)
        member = o.alert.wallet in large
        if o.gap_seconds is not None and o.gap_seconds <= policy.burst_seconds:
            key = (fold, "training_large" if member else "outside_training_large")
            stats = transitions[key]
            stats["pairs"] += 1
            stats["same_side"] += o.previous_side == o.alert.side
            stats["same_side_with_two_sizes"] += o.same_displayed_ticket is not None
            stats["same_side_equal_displayed_tao"] += o.same_displayed_ticket is True
            cohort_wallets[key][o.alert.wallet] += 1
        if fold == "train":
            continue
        if o.gap_seconds is not None and o.gap_seconds >= policy.quiet_seconds and o.prior_pool_tick is not None:
            quiet = quiet_ticks[fold, str(o.prior_pool_tick)]
            quiet["n"] += 1
            quiet["buys"] += o.alert.side == "BUY"
        prediction = {"train_only": frozen.predict(o)} if frozen.counts else {}
        if fold == "test" and expanding.counts:
            prediction["train_plus_validation"] = expanding.predict(o)
        personal = personal_ticket.get((o.alert.wallet, o.alert.side))
        pooled = pooled_ticket.get(o.alert.side)
        scored[o.alert.message_id] = {"fit": prediction, "training_turnover_cohort": member,
                                      "ticket_given_side_rao": {"wallet": personal, "pooled": pooled}}
        if personal is not None and pooled is not None and o.alert.tao_rao:
            err = ticket_errors[fold]
            err["n"] += 1
            err["wallet"] += abs(math.log(personal / o.alert.tao_rao))
            err["pooled"] += abs(math.log(pooled / o.alert.tao_rao))
        for fit, probabilities in prediction.items():
            for stratum in ("all", o.group, "training_large" if member else "outside_training_large"):
                scores[fold, fit, stratum].add(o, probabilities)
    for key, counts in cohort_wallets.items():
        transitions[key]["distinct_wallets"] = len(counts)
        transitions[key]["busiest_wallet_pairs"] = max(counts.values())
    return scored, {
        "training_eligible": frozen.counts.get(("global",), [0, 0])[1],
        "expanding_training_eligible": expanding.counts.get(("global",), [0, 0])[1],
        "training_turnover_cohort": [{"wallet": w, "gross_displayed_tao_rao": turnover[w]} for w in cohort],
        "scores": {"/".join(k): v.report() for k, v in sorted(scores.items())},
        "quiet_return_by_prior_tick": {"/".join(k): dict(v) for k, v in sorted(quiet_ticks.items())},
        "ticket_given_side": {fold: {"n": e["n"], "wallet_mean_absolute_log_error": e["wallet"] / e["n"],
                                     "pooled_mean_absolute_log_error": e["pooled"] / e["n"]} for fold, e in ticket_errors.items()},
        "short_gap_pairs": {"/".join(k): dict(v) for k, v in sorted(transitions.items())}}


@dataclass(frozen=True, slots=True)
class Mark:
    time: int
    block: int
    segment: int
    price_rao: int
    message_id: int


class MarkTape:
    """A tape of separately labelled Telegram pool marks, including ambiguity barriers."""

    def __init__(self, rows):
        self.by_net = defaultdict(list)
        for stamp, batch in groupby(rows, key=lambda o: o.alert.published):
            quoted = defaultdict(list)
            for o in batch:
                if o.alert.has_pool_panel and o.status in {
                    "eligible", "simultaneous_wallet_subnet", "ambiguous_subnet_label", "unknown_subnet_label", "nonadvancing_subnet_block"
                }:
                    quoted[o.alert.netuid].append(o)
            for net, group in quoted.items():
                o = group[0]
                mark = None
                if len(group) == 1 and o.status == "eligible" and o.alert.pool_price_rao:
                    mark = Mark(stamp, o.alert.block, o.segment, o.alert.pool_price_rao, o.alert.message_id)
                self.by_net[net].append((stamp, mark))

    def _first(self, o, window):
        tape = self.by_net.get(o.alert.netuid, ())
        stamp = o.alert.published
        index = bisect_left(tape, stamp + window[0], key=lambda v: v[0])
        if index == len(tape) or tape[index][0] > stamp + window[1]:
            return None, "no_mark_in_window"
        _, mark = tape[index]
        if mark is None or mark.segment != o.segment or mark.block <= o.alert.block:
            return None, "ambiguous_or_changed_market"
        return mark, None

    def outcome(self, o, policy):
        entry, reason = self._first(o, ENTRY_SECONDS)
        if entry is None:
            return {"status": "entry_" + reason}
        exit_mark, reason = self._first(o, EXIT_SECONDS)
        if exit_mark is None:
            return {"status": "exit_" + reason}
        if exit_mark.block <= entry.block or policy.fold(o.alert.published) != policy.fold(exit_mark.time):
            return {"status": "nonadvancing_or_cross_split"}
        unsigned = 10000 * math.log(exit_mark.price_rao / entry.price_rao)
        return {"status": "marked_not_filled", "entry_message_id": entry.message_id, "exit_message_id": exit_mark.message_id,
                "entry_time": entry.time, "exit_time": exit_mark.time, "entry_price_rao": entry.price_rao,
                "exit_price_rao": exit_mark.price_rao, "market_log_bps": unsigned,
                "signed_log_bps": unsigned if o.alert.side == "BUY" else -unsigned}


class MarkSummary:
    def __init__(self):
        self.reasons = Counter()
        self.signed_sum = 0.
        self.cells = defaultdict(lambda: {"BUY": [0., 0], "SELL": [0., 0]})

    def add(self, o, outcome):
        self.reasons[outcome["status"]] += 1
        if outcome["status"] == "marked_not_filled":
            self.signed_sum += outcome["signed_log_bps"]
            day = o.alert.published // 86400
            pair = self.cells[o.alert.netuid, o.segment, day][o.alert.side]
            pair[0] += outcome["market_log_bps"]
            pair[1] += 1

    def report(self):
        weeks = defaultdict(lambda: [0., 0])
        matched = []
        for (_, _, day), values in self.cells.items():
            (up, nu), (down, nd) = values["BUY"], values["SELL"]
            if nu and nd:
                delta = up / nu - down / nd
                matched.append(delta)
                week = weeks[_week(day * 86400)]
                week[0] += delta
                week[1] += 1
        n = self.reasons["marked_not_filled"]
        return {"eligible": self.reasons.total(), "marked": n, "by_status": dict(self.reasons),
                "mean_signed_log_bps": self.signed_sum / n if n else None,
                "matched_subnet_segment_days": len(matched),
                "buy_minus_sell_log_bps": sum(matched) / len(matched) if matched else None,
                "matched_weekly_95": _weekly_interval(weeks)}
