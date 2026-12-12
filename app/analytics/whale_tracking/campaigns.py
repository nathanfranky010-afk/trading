"""Causal grouping of *observed* alerts. This is not an inventory ledger."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from itertools import groupby

from app.analytics.whale_tracking.telegram_export import Alert, TRACKER_CHANNEL, TRACKER_SENDER

POLICY_VERSION = "btis-observed-campaign-v1"


@dataclass(frozen=True, slots=True)
class Policy:
    # Bounds are inclusive; UTC splits are half-open.
    validation_from: int = 1767225600  # 2026-01-01
    test_from: int = 1775001600  # 2026-04-01
    burst_seconds: int = 600
    quiet_seconds: int = 86400
    mark_fresh_seconds: int = 21600
    cohort_size: int = 50
    sender_id: str = TRACKER_SENDER

    def __post_init__(self):
        if not (0 < self.validation_from < self.test_from and 0 < self.burst_seconds < self.quiet_seconds
                and self.mark_fresh_seconds > 0 and self.cohort_size > 0 and self.sender_id):
            raise ValueError("invalid study policy: require ordered splits, positive windows and a tracker sender")

    def fold(self, stamp):
        if stamp < self.validation_from:
            return "train"
        return "validation" if stamp < self.test_from else "test"


def threshold_regime(channel_id, stamp):
    # Publication instants of the original 5% notice and the 3% bot acknowledgement.
    # An announcement is not evidence that every alert obeys this sole selection rule.
    if channel_id != TRACKER_CHANNEL or stamp is None or stamp < 1739922726:
        return "unknown"
    return "announced_5pct" if stamp < 1740404103 else "announced_3pct"


@dataclass(slots=True)
class Observation:
    alert: Alert
    status: str
    segment: int | None = None  # first message ID of a continuous observed subnet-label span
    kind: str | None = None
    campaign_id: str | None = None
    leg: int | None = None
    previous_id: int | None = None
    previous_side: str | None = None
    gap_seconds: int | None = None
    same_displayed_ticket: bool | None = None
    prior_pool_tick: int | None = None
    rotation_from_netuid: int | None = None
    prior_activity: dict | None = None

    @property
    def group(self):
        if self.kind in {"first_seen", "after_ambiguity"}:
            return "left_censored"
        if self.kind == "continuation":
            return "follow_up"
        return "start" if self.kind else None


@dataclass
class _Market:
    high_block: int = -1
    name: str | None = None
    segment: int | None = None
    ticks: deque = field(default_factory=lambda: deque(maxlen=2))
    activity: _Activity | None = None

    def prior_tick(self, stamp, block, max_age):
        if len(self.ticks) != 2:
            return None
        first, last = self.ticks
        if not (first[1] < last[1] < block and stamp - last[0] <= max_age and last[0] - first[0] <= max_age):
            return None
        return (last[2] > first[2]) - (last[2] < first[2])


class _Activity:
    """Trailing 24h observed turnover; never impute an unknown ticket as zero."""

    def __init__(self, start):
        self.start = start
        self.queue = deque()
        self.totals = Counter()
        self.wallets = defaultdict(Counter)

    def update(self, a, sign):
        for totals in (self.totals, self.wallets[a.wallet]):
            totals["n"] += sign
            if a.tao_rao is None:
                totals["unknown"] += sign
            else:
                totals["gross"] += sign * a.tao_rao
                totals["net"] += sign * (a.tao_rao if a.side == "BUY" else -a.tao_rao)
        if not self.wallets[a.wallet]["n"]:
            del self.wallets[a.wallet]

    def append(self, a):
        self.queue.append(a)
        self.update(a, 1)

    def prior(self, stamp, wallet):
        while self.queue and self.queue[0].published < stamp - 86400:
            self.update(self.queue.popleft(), -1)
        w = self.wallets.get(wallet, Counter())
        t = self.totals
        complete_span = stamp - self.start >= 86400
        return {"full_day_since_segment_first_seen": complete_span, "subnet_alerts": t["n"], "distinct_wallets": len(self.wallets),
                "wallet_alerts": w["n"], "missing_subnet_sizes": t["unknown"],
                "wallet_net_displayed_tao_rao": w["net"] if complete_span and w["n"] and not w["unknown"] else None,
                "subnet_net_displayed_tao_rao": t["net"] if complete_span and t["n"] and not t["unknown"] else None,
                "wallet_gross_share_bps": (10000 * w["gross"] // t["gross"]
                                           if complete_span and t["gross"] and not t["unknown"] else None)}


def _exclude(a, policy):
    if a.edited:
        return "edited_original_unavailable"
    if a.forwarded or a.sender_id != policy.sender_id:
        return "untrusted_sender_or_forward"
    if a.published is None:
        return "unknown_publication_time"
    if a.wallet is None or a.block is None or a.extrinsic_index is None:
        return "unresolved_identity"
    if not a.netuid:
        return "unknown_alpha_market"
    return None


def _classify(obs, previous, had_gap, market, policy, channel_id):
    a = obs.alert
    obs.segment = market.segment
    obs.prior_pool_tick = market.prior_tick(a.published, a.block, policy.mark_fresh_seconds)
    obs.prior_activity = market.activity.prior(a.published, a.wallet)
    if previous is None:
        obs.kind = "after_ambiguity" if had_gap else "first_seen"
    else:
        p = previous.alert
        obs.previous_id, obs.previous_side = p.message_id, p.side
        gap = obs.gap_seconds = a.published - p.published
        if p.tao_rao is not None and a.tao_rao is not None and p.side == a.side:
            obs.same_displayed_ticket = p.tao_rao == a.tao_rao
        if gap >= policy.quiet_seconds:
            obs.kind = "quiet_return"
        elif p.side != a.side:
            obs.kind = "direction_change"
        elif gap <= policy.burst_seconds:
            obs.kind = "continuation"
        else:
            obs.kind = "new_burst"
    if obs.kind == "continuation":
        obs.campaign_id, obs.leg = previous.campaign_id, previous.leg + 1
    else:
        obs.campaign_id, obs.leg = f"{channel_id}:{a.message_id}", 1


def observe(alerts: list[Alert], channel_id: int, policy: Policy) -> list[Observation]:
    previous = {}  # (wallet, netuid, segment) -> observation, or None after ambiguous ordering
    last_wallet = {}
    wallet_high = {}
    seen_legs = set()
    markets = defaultdict(_Market)
    out = []
    ordered = sorted(alerts, key=lambda a: (a.published or 0, a.message_id))
    for stamp, batch in groupby(ordered, key=lambda a: a.published):
        by_net = defaultdict(list)
        wallet_updates = defaultdict(list)
        batch_high = {}
        wallet_arrivals = Counter()
        for a in batch:
            status = _exclude(a, policy)
            obs = Observation(a, status or "eligible")
            out.append(obs)
            if status is None:
                by_net[a.netuid].append(obs)
                batch_high[a.wallet] = max(batch_high.get(a.wallet, -1), a.block)
                wallet_arrivals[a.wallet] += 1
        for net, group in by_net.items():
            market = markets[net]
            current = []
            batch_legs = set()
            for obs in group:
                a = obs.alert
                ref = (a.block, a.extrinsic_index, net, a.wallet, a.side)
                if ref in seen_legs:
                    obs.status = "repeat_leg_reference"
                    continue
                batch_legs.add(ref)
                if a.block <= market.high_block:
                    obs.status = "nonadvancing_subnet_block"
                    key = (a.wallet, net, market.segment)
                    prior = previous.get(key)
                    if prior is None or a.block >= prior.alert.block:
                        previous[key] = None
                        wallet_updates[a.wallet].append(None)
                    if a.block == market.high_block:
                        market.ticks.clear()
                    continue
                current.append(obs)
            seen_legs.update(batch_legs)
            if not current:
                continue
            market.high_block = max(o.alert.block for o in current)
            names = {o.alert.label.casefold() for o in current}
            unknown_label = bool(names & {"", "unknown", "unknown subnet", "reserved", "subnet name set: reserved"})
            if len(names) != 1 or unknown_label:
                market.name = market.segment = None
                market.ticks.clear()
                for obs in current:
                    obs.status = "unknown_subnet_label" if unknown_label else "ambiguous_subnet_label"
                    wallet_updates[obs.alert.wallet].append(None)
                continue
            name = names.pop()
            if name != market.name:
                market.name, market.segment = name, current[0].alert.message_id
                market.ticks.clear()
                market.activity = _Activity(stamp)
            wallet_counts = Counter(o.alert.wallet for o in current)
            for obs in current:
                a = obs.alert
                key = (a.wallet, net, market.segment)
                if wallet_counts[a.wallet] > 1:
                    obs.status = "simultaneous_wallet_subnet"
                    previous[key] = None
                    wallet_updates[a.wallet].append(None)
                    continue
                _classify(obs, previous.get(key), key in previous, market, policy, channel_id)
                previous[key] = obs
                last = last_wallet.get(a.wallet)
                if (last and wallet_arrivals[a.wallet] == 1 and last.side == "SELL" and a.side == "BUY" and net != last.netuid
                        and a.block > wallet_high[a.wallet] and stamp - last.published <= policy.burst_seconds):
                    obs.rotation_from_netuid = last.netuid  # adjacency only, never traced capital
                wallet_updates[a.wallet].append(a)
            for obs in current:
                if obs.status == "eligible":
                    market.activity.append(obs.alert)
            quoted = [o for o in current if o.alert.has_pool_panel]
            if len(quoted) == 1 and quoted[0].status == "eligible" and quoted[0].alert.pool_price_rao:
                a = quoted[0].alert
                market.ticks.append((stamp, a.block, a.pool_price_rao))
            elif quoted:
                market.ticks.clear()
        for wallet, updates in wallet_updates.items():
            action = updates[0] if len(updates) == 1 else None
            last_wallet[wallet] = action if action and action.block > wallet_high.get(wallet, -1) else None
        for wallet, block in batch_high.items():
            wallet_high[wallet] = max(wallet_high.get(wallet, -1), block)
    return out
