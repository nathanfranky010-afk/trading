"""Capital flows from classified stake events. Transfers are not trades."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.analytics.market import WINDOW_SECONDS
from app.database.models import CapitalFlow

FORMULA_VERSION = "capital-flow-spec491-v1"
FEE_RATE = 33
FEE_DENOMINATOR = 65535
TRANSFER_EVENTS = frozenset(
    {"StakeTransferred", "StakeMoved", "StakeSwapped", "StakeAndHotkeyTransferred"}
)


@dataclass(frozen=True)
class ClassifiedStake:
    tx_type: str
    lifecycle_id: int
    coldkey: str
    block_number: int
    event_index: int
    block_time: datetime
    tao_net_rao: int | None = None
    tao_gross_rao: int | None = None
    alpha_gross_rao: int | None = None


@dataclass(frozen=True)
class ReservePoint:
    lifecycle_id: int
    block_time: datetime
    tao_reserve_rao: int


def classify_stake(
    event_name: str,
    attributes: tuple | list,
    *,
    market_kind: str,
    lifecycle_id: int,
    block_number: int,
    event_index: int,
    block_time: datetime,
    companion_events: frozenset[str] = frozenset(),
) -> ClassifiedStake | None:
    """Map one spec 491 stake event. A failed fee identity returns None."""
    coldkey = str(attributes[0])
    if event_name == "StakeAdded":
        tao = int(attributes[2])
        alpha = int(attributes[3])
        fee = int(attributes[5])
        if market_kind == "root":
            return _row("root_stake_add", lifecycle_id, coldkey, block_number, event_index, block_time, tao_gross_rao=tao)
        if fee != (tao * FEE_RATE) // FEE_DENOMINATOR:
            return None
        return _row(
            "alpha_buy",
            lifecycle_id,
            coldkey,
            block_number,
            event_index,
            block_time,
            tao_net_rao=tao - fee,
            tao_gross_rao=tao,
            alpha_gross_rao=alpha,
        )
    if event_name == "StakeRemoved":
        tao = int(attributes[2])
        alpha_field = int(attributes[3])
        fee = int(attributes[5])
        if fee == 0 and companion_events & TRANSFER_EVENTS:
            return _row(
                "stake_transfer",
                lifecycle_id,
                coldkey,
                block_number,
                event_index,
                block_time,
                tao_gross_rao=tao,
            )
        alpha_gross = alpha_field + fee
        if market_kind != "alpha_amm" or fee != (alpha_gross * FEE_RATE) // FEE_DENOMINATOR:
            return None
        return _row(
            "alpha_sell",
            lifecycle_id,
            coldkey,
            block_number,
            event_index,
            block_time,
            tao_gross_rao=tao,
            alpha_gross_rao=alpha_gross,
        )
    return None


def flow_rows(
    lifecycle_ids: tuple[int, ...],
    scanned_ids: frozenset[int],
    events: tuple[ClassifiedStake, ...],
    reserves: tuple[ReservePoint, ...],
    *,
    interval: str,
    as_of_time: datetime,
) -> list[CapitalFlow]:
    """Aggregate finished buckets. An unscanned lifecycle is NULL, not zero."""
    duration = WINDOW_SECONDS[interval]
    buckets = sorted(
        {
            _bucket_start(item.block_time, duration)
            for item in (*events, *reserves)
            if _bucket_closed(item.block_time, as_of_time, duration)
        }
    )
    complete = set(lifecycle_ids) <= scanned_ids and len(lifecycle_ids) > 0
    rows: list[CapitalFlow] = []
    previous_net: dict[int, int | None] = {}
    for bucket in buckets:
        end = bucket + timedelta(seconds=duration)
        nets: dict[int, int | None] = {}
        built: dict[int, CapitalFlow] = {}
        for lifecycle_id in lifecycle_ids:
            if lifecycle_id not in scanned_ids:
                nets[lifecycle_id] = None
                built[lifecycle_id] = _empty(lifecycle_id, interval, bucket)
                continue
            inside = [
                event
                for event in events
                if event.lifecycle_id == lifecycle_id and bucket <= event.block_time < end
            ]
            buys = [event for event in inside if event.tx_type == "alpha_buy"]
            sells = [event for event in inside if event.tx_type == "alpha_sell"]
            transfers = [event for event in inside if event.tx_type == "stake_transfer"]
            buy_tao = sum(event.tao_net_rao or 0 for event in buys)
            sell_tao = sum(event.tao_gross_rao or 0 for event in sells)
            net = buy_tao - sell_tao
            nets[lifecycle_id] = net
            first, last = _boundaries(reserves, lifecycle_id, bucket, end)
            delta = None if first is None or last is None else last - first
            residual = None if delta is None else delta - net
            built[lifecycle_id] = CapitalFlow(
                lifecycle_id=lifecycle_id,
                interval=interval,
                bucket_start=bucket,
                user_buy_tao_rao=Decimal(buy_tao),
                user_sell_tao_rao=Decimal(sell_tao),
                user_net_tao_rao=Decimal(net),
                user_buy_alpha_rao=Decimal(sum(event.alpha_gross_rao or 0 for event in buys)),
                user_sell_alpha_rao=Decimal(sum(event.alpha_gross_rao or 0 for event in sells)),
                root_stake_tao_rao=Decimal(sum(event.tao_gross_rao or 0 for event in inside if event.tx_type == "root_stake_add")),
                transfer_tao_equivalent_rao=Decimal(sum(event.tao_gross_rao or 0 for event in transfers)),
                reserve_delta_tao_rao=None if delta is None else Decimal(delta),
                protocol_residual_tao_rao=None if residual is None else Decimal(residual),
                relative_strength=None,
                rotating_wallet_count=None,
                formula_version=FORMULA_VERSION,
            )
            previous_net[lifecycle_id] = net
        total = None if any(value is None for value in nets.values()) else sum(nets.values())
        for lifecycle_id, row in built.items():
            net = nets[lifecycle_id]
            if complete and total not in (None, 0) and net is not None:
                row.relative_strength = Decimal(net) / Decimal(total)
            if complete:
                row.rotating_wallet_count = _rotation(events, lifecycle_id, bucket, end)
            rows.append(row)
    return rows


def store_flows(session: Session, rows: list[CapitalFlow]) -> None:
    for row in rows:
        current = session.get(CapitalFlow, (row.lifecycle_id, row.interval, row.bucket_start))
        if current is None:
            session.add(row)
            continue
        for name in (
            "user_buy_tao_rao",
            "user_sell_tao_rao",
            "user_net_tao_rao",
            "user_buy_alpha_rao",
            "user_sell_alpha_rao",
            "root_stake_tao_rao",
            "transfer_tao_equivalent_rao",
            "reserve_delta_tao_rao",
            "protocol_residual_tao_rao",
            "relative_strength",
            "rotating_wallet_count",
            "formula_version",
        ):
            setattr(current, name, getattr(row, name))


def _rotation(events: tuple[ClassifiedStake, ...], lifecycle_id: int, bucket: datetime, end: datetime) -> int:
    """Coldkeys with a buy and a sell on different lifecycles. This is co-occurrence, not intent."""
    buys: dict[str, set[int]] = {}
    sells: dict[str, set[int]] = {}
    for event in events:
        if not bucket <= event.block_time < end:
            continue
        if event.tx_type == "alpha_buy":
            buys.setdefault(event.coldkey, set()).add(event.lifecycle_id)
        elif event.tx_type == "alpha_sell":
            sells.setdefault(event.coldkey, set()).add(event.lifecycle_id)
    count = 0
    for coldkey, buy_ids in buys.items():
        sell_ids = sells.get(coldkey, set())
        if lifecycle_id in buy_ids | sell_ids and buy_ids and sell_ids and buy_ids != sell_ids:
            count += 1
    return count


def _boundaries(
    reserves: tuple[ReservePoint, ...], lifecycle_id: int, bucket: datetime, end: datetime
) -> tuple[int | None, int | None]:
    inside = [point for point in reserves if point.lifecycle_id == lifecycle_id and bucket <= point.block_time < end]
    if len(inside) < 2:
        return None, None
    ordered = sorted(inside, key=lambda point: point.block_time)
    return ordered[0].tao_reserve_rao, ordered[-1].tao_reserve_rao


def _bucket_start(moment: datetime, duration: int) -> datetime:
    epoch = int(moment.timestamp())
    return datetime.fromtimestamp(epoch - (epoch % duration), tz=moment.tzinfo)


def _bucket_closed(moment: datetime, as_of_time: datetime, duration: int) -> bool:
    return _bucket_start(moment, duration) + timedelta(seconds=duration) <= as_of_time


def _empty(lifecycle_id: int, interval: str, bucket: datetime) -> CapitalFlow:
    return CapitalFlow(
        lifecycle_id=lifecycle_id,
        interval=interval,
        bucket_start=bucket,
        formula_version=FORMULA_VERSION,
    )


def _row(tx_type: str, lifecycle_id: int, coldkey: str, block_number: int, event_index: int, block_time: datetime, **amounts: int) -> ClassifiedStake:
    return ClassifiedStake(
        tx_type=tx_type,
        lifecycle_id=lifecycle_id,
        coldkey=coldkey,
        block_number=block_number,
        event_index=event_index,
        block_time=block_time,
        **amounts,
    )
