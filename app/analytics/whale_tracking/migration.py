"""Ordered public stake flows. Wallet identity, funding, and ownership are different claims."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from app.analytics.quant_archive import Archive, Capture, Frame, unique_trades
from app.analytics.quant_features import source_ref

MIGRATION_VERSION = "btas-ordered-flow-v1"


@dataclass
class Lot:
    lifecycle: int
    slot: int
    event: tuple[int, int]
    remaining: int
    whale_size: bool


@dataclass
class Edge:
    amount: int = 0
    sources: set = field(default_factory=set)
    destinations: set = field(default_factory=set)
    wallets: set = field(default_factory=set)
    whale_wallets: set = field(default_factory=set)
    evidence: list = field(default_factory=list)


def entity_hypotheses(wallets, archive: Archive, frame: Frame):
    candidates = defaultdict(dict)
    for link in archive.links:
        if (link.wallet not in wallets or link.basis == "timing_only" or link.strength <= 0
                or link.available_block > frame.block or link.available_at > frame.decision_at):
            continue
        evidence = candidates[link.entity].setdefault(link.wallet, {})
        key = (link.source_id, link.basis, link.available_block, link.available_at.isoformat())
        evidence[key] = max(link.strength, evidence.get(key, 0))
    return [
        {"entity": entity, "wallet": wallet, "strength": str(max(evidence.values())),
         "ownership_proven": False,
         "evidence": [{"source": key[0], "basis": key[1], "available_block": key[2], "available_at": key[3],
                       "strength": str(value)} for key, value in sorted(evidence.items())]}
        for entity, members in sorted(candidates.items()) for wallet, evidence in sorted(members.items())
    ]


def migration_evidence(archive: Archive, frame: Frame, windows: list[dict[int, Capture]]):
    """FIFO is an allocation of observed proceeds, not proof that specific funds migrated."""
    result = {"version": MIGRATION_VERSION, "status": "incomplete_scan", "whales": [], "edges": [],
              "entity_hypotheses": [], "inputs": [], "anonymous_events": None}
    if len(windows) != archive.spec.window or not all(windows):
        return result
    events = []
    for captures in windows:
        for capture in captures.values():
            result["inputs"].append(source_ref(capture))
            trades = unique_trades(capture)
            if trades is None:
                return result
            for trade in trades:
                if trade.tx_type not in {"alpha_buy", "alpha_sell"}:
                    continue
                if trade.tao_gross_rao is None or (trade.tx_type == "alpha_buy" and trade.tao_net_rao is None):
                    return result
                events.append((trade, capture.market.block_number))
    lots, nets, edges = defaultdict(deque), defaultdict(int), defaultdict(Edge)
    anonymous = 0
    for trade, slot in sorted(events, key=lambda item: (item[0].block_number, item[0].event_index)):
        wallet, life = trade.coldkey, trade.lifecycle_id
        if not wallet.strip():
            anonymous += 1
            continue
        key = (trade.block_number, trade.event_index)
        gross = trade.tao_gross_rao
        buy = trade.tx_type == "alpha_buy"
        whale_size = gross >= archive.spec.whale_min_rao
        if whale_size:
            nets[wallet, life] += trade.tao_net_rao if buy else -gross
        if not buy:
            if gross:
                lots[wallet].append(Lot(life, slot, key, gross, whale_size))
            continue
        # Even a same-lifecycle rebuy consumes proceeds. Never assign the same rao to two edges.
        while gross and lots[wallet]:
            lot = lots[wallet][0]
            used = min(gross, lot.remaining)
            if lot.lifecycle != life:
                edge = edges[lot.lifecycle, life]
                edge.amount += used
                edge.sources.add(lot.slot)
                edge.destinations.add(slot)
                edge.wallets.add(wallet)
                if whale_size and lot.whale_size:
                    edge.whale_wallets.add(wallet)
                edge.evidence.append({"wallet": wallet, "sell": lot.event, "buy": key, "matched_rao": used})
            gross -= used
            lot.remaining -= used
            if not lot.remaining:
                lots[wallet].popleft()
    result.update(status="observed", anonymous_events=anonymous)
    for (wallet, life), net in sorted(nets.items()):
        state = "accumulation" if net > 0 else "distribution" if net < 0 else "balanced"
        result["whales"].append({"wallet": wallet, "lifecycle_id": life, "net_rao": net, "state": state})
    wallets = {wallet for wallet, _ in nets}
    for (source, dest), edge in sorted(edges.items()):
        wallets.update(edge.wallets)
        reverse = edges.get((dest, source))
        net = edge.amount - (reverse.amount if reverse else 0)
        result["edges"].append({
            "source": source, "destination": dest, "matched_rao": edge.amount, "directional_net_rao": net,
            "sell_slots": sorted(edge.sources), "buy_slots": sorted(edge.destinations),
            "persistent": min(len(edge.sources), len(edge.destinations)) >= 2 and net > 0,
            "wallets": sorted(edge.wallets), "whale_rotation_wallets": sorted(edge.whale_wallets), "evidence": edge.evidence,
        })
    result["entity_hypotheses"] = entity_hypotheses(wallets, archive, frame)
    return result


def switch_basis(source: Capture, destination: Capture, reference: int, extra_cost: int):
    """Start both arms with the same alpha; quote the entire source exit and exact funded entry."""
    basis = source.quote("tao_to_alpha", reference)
    source_alpha = None if basis is None else basis.output_rao
    exit_quote = source.quote("alpha_to_tao", source_alpha)
    proceeds = None if exit_quote is None else exit_quote.output_rao
    # Pay the source exit and destination entry costs before sizing the funded buy.
    funded = None if proceeds is None or proceeds <= 2 * extra_cost else proceeds - 2 * extra_cost
    entry = destination.quote("tao_to_alpha", funded)
    dest_alpha = None if entry is None else entry.output_rao
    liquidate = destination.quote("alpha_to_tao", dest_alpha)
    return {
        "source_alpha_rao": source_alpha, "source_exit_tao_rao": proceeds, "destination_alpha_rao": dest_alpha,
        "funded_entry_tao_rao": funded, "extra_cost_per_leg_rao": extra_cost,
        # The common terminal exit cost cancels between immediate hold liquidation and switch liquidation.
        "immediate_switch_cost_rao": None if liquidate is None else proceeds - liquidate.output_rao,
        "status": "quoted" if dest_alpha else "missing_executable_switch",
    }


def switch_outcome(basis: dict, source: Capture | None, destination: Capture | None):
    if basis["status"] != "quoted" or source is None or destination is None:
        return None
    stay = source.quote("alpha_to_tao", basis["source_alpha_rao"])
    switch = destination.quote("alpha_to_tao", basis["destination_alpha_rao"])
    if stay is None or switch is None:
        return None
    fee = basis["extra_cost_per_leg_rao"]
    return {"hold_tao_rao": stay.output_rao - fee, "switch_tao_rao": switch.output_rao - fee,
            "net_advantage_rao": switch.output_rao - stay.output_rao}
