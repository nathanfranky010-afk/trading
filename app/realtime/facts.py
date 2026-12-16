"""Block facts in the same units as capital flows and whale sums.

Volume is user buy TAO plus user sell TAO. Net flow is buy minus sell, matching
``user_net_tao_rao``. Whale value counts each ``large_buy`` and ``large_sell``
once per block and event index, matching the analytics distinct-on sum.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SubnetFact:
    volume_rao: int = 0
    net_flow_rao: int = 0
    whale_buy_rao: int = 0
    whale_sell_rao: int = 0
    whale_events: int = 0
    spot_rao: int | None = None

    def whale_net_rao(self) -> int:
        return self.whale_buy_rao - self.whale_sell_rao


@dataclass
class BlockFacts:
    block_number: int
    block_hash: str
    arrived_at: float | None = None
    subnets: dict[int, SubnetFact] = field(default_factory=dict)
    whales_provisional: bool = False


def flow_legs(tx_type: str, tao_rao, fee_rao, tao_gross_rao) -> tuple[int | None, int | None] | None:
    """Buy net and sell gross for one stored trade, matching capital-flow aggregation.

    An alpha buy contributes ``tao_rao - fee_rao``. An alpha sell contributes
    ``tao_gross_rao``. Other transaction types are not user flow.
    """
    if tx_type == "alpha_buy":
        if tao_rao is None or fee_rao is None:
            return None
        return (int(tao_rao) - int(fee_rao), None if tao_gross_rao is None else int(tao_gross_rao))
    if tx_type == "alpha_sell":
        return (None, None if tao_gross_rao is None else int(tao_gross_rao))
    return None


def aggregate_block(
    *,
    trades: list[tuple[int, str, int | None, int | None]],
    whales: list[tuple[int, int | None, str, int | None]],
    spots: dict[int, int | None],
) -> dict[int, SubnetFact]:
    """Build one block's per-netuid facts.

    ``trades`` rows are ``(netuid, tx_type, tao_net_rao, tao_gross_rao)``.
    ``whales`` rows are ``(netuid, event_index, event_type, value_tao_rao)``.
    """
    facts: dict[int, SubnetFact] = {}
    for netuid, tx_type, tao_net, tao_gross in trades:
        row = facts.setdefault(int(netuid), SubnetFact())
        if tx_type == "alpha_buy":
            amount = int(tao_net or 0)
            row.volume_rao += amount
            row.net_flow_rao += amount
        elif tx_type == "alpha_sell":
            amount = int(tao_gross or 0)
            row.volume_rao += amount
            row.net_flow_rao -= amount
    seen: set[tuple[int, int | None]] = set()
    for netuid, event_index, event_type, value in whales:
        if event_type not in {"large_buy", "large_sell"}:
            continue
        key = (int(netuid), event_index)
        if key in seen:
            continue
        seen.add(key)
        row = facts.setdefault(int(netuid), SubnetFact())
        row.whale_events += 1
        amount = 0 if value is None else int(value)
        if event_type == "large_buy":
            row.whale_buy_rao += amount
        else:
            row.whale_sell_rao += amount
    for netuid, spot in spots.items():
        row = facts.setdefault(int(netuid), SubnetFact())
        row.spot_rao = None if spot is None else int(spot)
    return facts


def price_change(spots: list[int | None]) -> int | None:
    """Last observed spot minus the first. One observation is a zero change."""
    seen = [spot for spot in spots if spot is not None]
    if not seen:
        return None
    return int(seen[-1]) - int(seen[0])
