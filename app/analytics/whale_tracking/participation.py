"""Point-in-time actor hypotheses and subsequent, separately attributable alpha demand."""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from app.analytics.quant_archive import Archive, Capture, Frame, unique_trades
from app.analytics.whale_tracking.migration import entity_hypotheses

VERSION = "btas-participation-v1"
STRONG_LINK = Decimal("0.8")


@dataclass
class ActorFlow:
    wallets: set[str] = field(default_factory=set)
    possible_entities: set[str] = field(default_factory=set)
    net_tao_rao: int = 0
    net_alpha_rao: int = 0
    bought_remaining: int = 0
    round_trip_alpha_rao: int = 0
    threshold_block: int | None = None
    alpha_changes: list[tuple[int, int]] = field(default_factory=list)

    def apply(self, event, threshold):
        buy = event.tx_type == "alpha_buy"
        alpha = event.alpha_gross_rao
        if buy:
            self.bought_remaining += alpha
        else:
            matched = min(self.bought_remaining, alpha)
            self.bought_remaining -= matched
            self.round_trip_alpha_rao += matched
        delta = alpha if buy else -alpha
        self.net_alpha_rao += delta
        self.net_tao_rao += event.tao_net_rao if buy else -event.tao_gross_rao
        self.alpha_changes.append((event.block_number, delta))
        if self.net_tao_rao < threshold or self.net_alpha_rao <= 0:
            self.threshold_block = None
        elif self.threshold_block is None and buy:
            self.threshold_block = event.block_number


def _owners(hypotheses):
    possible, supported = defaultdict(set), defaultdict(set)
    for claim in hypotheses:
        wallet, entity = claim["wallet"], claim["entity"]
        possible[wallet].add(entity)
        strong = [e for e in claim["evidence"] if Decimal(e["strength"]) >= STRONG_LINK]
        public_sources = {e["source"] for e in strong if e["basis"] == "public_label"}
        if any(e["basis"] == "signed_attestation" for e in strong) or len(public_sources) >= 2:
            supported[wallet].add(entity)
    # Competing strong claims retain the original wallet as the unit of accounting.
    groups = {w: "entity:" + next(iter(names)) for w, names in supported.items() if len(names) == 1}
    return groups, possible


def participation(archive: Archive, frame: Frame, captures: list[Capture | None]) -> dict:
    """Net repeated detector hits once. A traded-out lot is not confirmed accumulation."""
    unknown = {"version": VERSION, "status": "unknown", "accumulators": [], "distributors": [],
               "follow_through": [], "actors": {}, "hypotheses": []}
    events = []
    for cap in captures:
        trades = unique_trades(cap) if cap is not None else None
        if trades is None:
            return {**unknown, "reason": "unobserved_trade_window"}
        for event in trades:
            if event.tx_type not in ("alpha_buy", "alpha_sell"):
                continue
            if (not event.coldkey.strip() or event.tao_gross_rao is None or event.alpha_gross_rao is None
                    or (event.tx_type == "alpha_buy" and event.tao_net_rao is None)):
                return {**unknown, "reason": "unattributable_trade"}
            events.append(event)
    claims = entity_hypotheses({e.coldkey for e in events}, archive, frame)
    groups, possible = _owners(claims)
    actors = defaultdict(ActorFlow)
    threshold = archive.spec.whale_min_rao
    for event in sorted(events, key=lambda e: (e.block_number, e.event_index)):
        flow = actors[groups.get(event.coldkey, "wallet:" + event.coldkey)]
        flow.wallets.add(event.coldkey)
        flow.possible_entities.update(possible[event.coldkey])
        flow.apply(event, threshold)
    accumulators = sorted(key for key, flow in actors.items() if flow.threshold_block is not None)
    distributors = sorted(key for key, f in actors.items() if f.net_tao_rao <= -threshold and f.net_alpha_rao < 0)
    follows = []
    for lead in accumulators:
        first = actors[lead]
        for key, follower in sorted(actors.items()):
            if key == lead or first.possible_entities & follower.possible_entities:
                continue  # A weak shared hypothesis cannot pool flows OR supply independent confirmation.
            if follower.net_alpha_rao <= 0 or follower.net_tao_rao <= 0:
                continue
            later = sum(delta for block, delta in follower.alpha_changes if block > first.threshold_block)
            if later > 0:
                follows.append({"lead": lead, "follower": key, "after_block": first.threshold_block,
                                "subsequent_net_alpha_rao": later})
    return {
        "version": VERSION, "status": "observed", "hypotheses": claims, "accumulators": accumulators,
        "distributors": distributors, "follow_through": follows,
        "actors": {key: {"wallets": sorted(f.wallets), "net_tao_rao": f.net_tao_rao, "net_alpha_rao": f.net_alpha_rao,
                         "buy_then_sell_alpha_rao": f.round_trip_alpha_rao, "threshold_block": f.threshold_block}
                   for key, f in sorted(actors.items())},
    }
