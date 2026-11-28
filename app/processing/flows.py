"""Capital flows from documented stake and reserve identities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.blockchain.runtimes import PROFILES, runtime_profile
from app.core.errors import RuntimeUnsupported
from app.database.models import CapitalFlow
from app.processing.candles import bucket_start
from app.processing.trades import ClassifiedTrade

FORMULA_VERSION = PROFILES[491].flow_formula
FORMULA_VERSIONS = {spec: profile.flow_formula for spec, profile in PROFILES.items()}


def flow_formula(spec_version: int | None) -> str:
    """Formula for this spec, including a decoder bound from a stored COMPATIBLE row."""
    try:
        return runtime_profile(spec_version).flow_formula
    except RuntimeUnsupported as exc:
        raise ValueError(f"spec {spec_version} has no flow formula version") from exc


INTERVALS = ("1m", "5m", "15m", "1h", "4h", "24h", "7d", "30d")


@dataclass
class FlowInput:
    lifecycle_id: int
    scanned: bool
    buys: list[ClassifiedTrade] = field(default_factory=list)
    sells: list[ClassifiedTrade] = field(default_factory=list)
    root_stake_tao_rao: int = 0
    transfer_tao_equivalent_rao: int = 0
    reserve_first_rao: int | None = None
    reserve_last_rao: int | None = None
    emission_tao_in_rao: int = 0
    emission_alpha_in_rao: int = 0
    emission_alpha_out_rao: int = 0


@dataclass(frozen=True)
class FlowRow:
    lifecycle_id: int
    interval: str
    bucket_start: datetime
    user_buy_tao_rao: int | None
    user_sell_tao_rao: int | None
    user_net_tao_rao: int | None
    user_buy_alpha_rao: int | None
    user_sell_alpha_rao: int | None
    root_stake_tao_rao: int | None
    transfer_tao_equivalent_rao: int | None
    reserve_delta_tao_rao: int | None
    protocol_residual_tao_rao: int | None
    emission_tao_in_rao: int | None
    emission_alpha_in_rao: int | None
    emission_alpha_out_rao: int | None
    relative_strength: Decimal | None
    rotating_wallet_count: int | None
    formula_version: str


def build_flows(
    inputs: list[FlowInput],
    *,
    universe: set[int],
    when: datetime,
    interval: str,
) -> list[FlowRow]:
    """One row per scanned lifecycle. A missing universe member nulls every strength."""
    covered = {item.lifecycle_id for item in inputs if item.scanned}
    complete = universe <= covered and all(item.scanned for item in inputs)
    nets: dict[int, int | None] = {}
    prepared: list[tuple[FlowInput, dict]] = []
    for item in inputs:
        if not item.scanned:
            continue
        buy_tao = sum(trade.tao_net_rao or 0 for trade in item.buys)
        sell_tao = sum(trade.tao_gross_rao or 0 for trade in item.sells)
        net = buy_tao - sell_tao
        nets[item.lifecycle_id] = net
        delta = _delta(item.reserve_first_rao, item.reserve_last_rao)
        prepared.append(
            (
                item,
                {
                    "user_buy_tao_rao": buy_tao,
                    "user_sell_tao_rao": sell_tao,
                    "user_net_tao_rao": net,
                    "user_buy_alpha_rao": sum(trade.alpha_gross_rao or 0 for trade in item.buys),
                    "user_sell_alpha_rao": sum(trade.alpha_gross_rao or 0 for trade in item.sells),
                    "reserve_delta_tao_rao": delta,
                    "protocol_residual_tao_rao": None if delta is None else delta - net,
                },
            )
        )
    total = sum(value for value in nets.values() if value is not None) if complete else None
    rotating = _rotating(inputs) if complete else {}
    start = bucket_start(when, interval)
    rows: list[FlowRow] = []
    for item, values in prepared:
        net = values["user_net_tao_rao"]
        strength = None
        if complete and total not in (None, 0):
            strength = Decimal(net) / Decimal(total)
        count = None if not complete else len(rotating.get(item.lifecycle_id, set()))
        rows.append(
            FlowRow(
                lifecycle_id=item.lifecycle_id,
                interval=interval,
                bucket_start=start,
                user_buy_tao_rao=values["user_buy_tao_rao"],
                user_sell_tao_rao=values["user_sell_tao_rao"],
                user_net_tao_rao=values["user_net_tao_rao"],
                user_buy_alpha_rao=values["user_buy_alpha_rao"],
                user_sell_alpha_rao=values["user_sell_alpha_rao"],
                root_stake_tao_rao=item.root_stake_tao_rao,
                transfer_tao_equivalent_rao=item.transfer_tao_equivalent_rao,
                reserve_delta_tao_rao=values["reserve_delta_tao_rao"],
                protocol_residual_tao_rao=values["protocol_residual_tao_rao"],
                emission_tao_in_rao=item.emission_tao_in_rao,
                emission_alpha_in_rao=item.emission_alpha_in_rao,
                emission_alpha_out_rao=item.emission_alpha_out_rao,
                relative_strength=strength,
                rotating_wallet_count=count,
                formula_version=FORMULA_VERSION,
            )
        )
    return rows


def build_all_intervals(
    inputs: list[FlowInput],
    *,
    universe: set[int],
    when: datetime,
) -> list[FlowRow]:
    rows: list[FlowRow] = []
    for interval in INTERVALS:
        rows.extend(build_flows(inputs, universe=universe, when=when, interval=interval))
    return rows


def store_flows(session: Session, rows: list[FlowRow]) -> None:
    for row in rows:
        session.add(
            CapitalFlow(
                lifecycle_id=row.lifecycle_id,
                interval=row.interval,
                bucket_start=row.bucket_start,
                user_buy_tao_rao=_decimal(row.user_buy_tao_rao),
                user_sell_tao_rao=_decimal(row.user_sell_tao_rao),
                user_net_tao_rao=_decimal(row.user_net_tao_rao),
                user_buy_alpha_rao=_decimal(row.user_buy_alpha_rao),
                user_sell_alpha_rao=_decimal(row.user_sell_alpha_rao),
                root_stake_tao_rao=_decimal(row.root_stake_tao_rao),
                transfer_tao_equivalent_rao=_decimal(row.transfer_tao_equivalent_rao),
                reserve_delta_tao_rao=_decimal(row.reserve_delta_tao_rao),
                protocol_residual_tao_rao=_decimal(row.protocol_residual_tao_rao),
                emission_tao_in_rao=_decimal(row.emission_tao_in_rao),
                emission_alpha_in_rao=_decimal(row.emission_alpha_in_rao),
                emission_alpha_out_rao=_decimal(row.emission_alpha_out_rao),
                relative_strength=row.relative_strength,
                rotating_wallet_count=row.rotating_wallet_count,
                formula_version=row.formula_version,
            )
        )
    session.flush()


def _delta(first: int | None, last: int | None) -> int | None:
    if first is None or last is None:
        return None
    return last - first


def _rotating(inputs: list[FlowInput]) -> dict[int, set[str]]:
    buys: dict[str, set[int]] = {}
    sells: dict[str, set[int]] = {}
    for item in inputs:
        if not item.scanned:
            continue
        for trade in item.buys:
            buys.setdefault(trade.coldkey, set()).add(item.lifecycle_id)
        for trade in item.sells:
            sells.setdefault(trade.coldkey, set()).add(item.lifecycle_id)
    touched: dict[int, set[str]] = {}
    for coldkey in set(buys) & set(sells):
        if buys[coldkey] == sells[coldkey]:
            continue
        for lifecycle_id in buys[coldkey] | sells[coldkey]:
            touched.setdefault(lifecycle_id, set()).add(coldkey)
    return touched


def _decimal(value: int | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)
