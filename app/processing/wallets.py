"""Wallet facts and whale thresholds. Co-occurrence does not create an owner link."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_CEILING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import WhaleSettings
from app.database.models import WalletAddress, WalletBalanceSnapshot, WalletTransaction, WhaleEvent
from app.database.models.base import RAO_PER_TAO
from app.processing.trades import ClassifiedTrade

DETECTOR = "whale"
MIN_PERCENTILE_HISTORY = 30


@dataclass(frozen=True)
class Transfer:
    source: str
    destination: str
    amount_rao: int


@dataclass(frozen=True)
class WhaleHit:
    event_type: str
    wallet: str
    tao_rao: int | None
    alpha_rao: int | None
    value_tao_rao: int
    threshold_name: str
    threshold_value: Decimal
    severity: str
    reason: str
    evidence: dict


def parse_transfer(attributes: dict) -> Transfer:
    return Transfer(
        source=str(attributes["from"]),
        destination=str(attributes["to"]),
        amount_rao=int(attributes["amount"]),
    )


def ownership_links(coldkeys: list[str]) -> list[dict]:
    """Wallets that only appear together are not treated as one owner."""
    return []


def threshold_hits(
    value_tao_rao: int,
    settings: WhaleSettings,
    *,
    reserve_tao_rao: int | None = None,
    history_tao_rao: list[int] | None = None,
    price_impact: Decimal | None = None,
) -> list[tuple[str, Decimal]]:
    hits: list[tuple[str, Decimal]] = []
    absolute = int(settings.absolute_tao * RAO_PER_TAO)
    if value_tao_rao >= absolute:
        hits.append(("absolute_tao", settings.absolute_tao))
    if reserve_tao_rao is not None and reserve_tao_rao > 0:
        share = Decimal(value_tao_rao) / Decimal(reserve_tao_rao)
        if share >= settings.reserve_fraction:
            hits.append(("reserve_fraction", settings.reserve_fraction))
    if history_tao_rao and len(history_tao_rao) >= MIN_PERCENTILE_HISTORY:
        cutoff = _percentile(history_tao_rao, settings.percentile)
        if value_tao_rao >= cutoff:
            hits.append(("percentile", settings.percentile))
    if price_impact is not None and price_impact >= settings.price_impact:
        hits.append(("price_impact", settings.price_impact))
    return hits


def buy_hits(
    trade: ClassifiedTrade,
    settings: WhaleSettings,
    *,
    reserve_tao_rao: int | None = None,
    history_tao_rao: list[int] | None = None,
    price_impact: Decimal | None = None,
) -> list[WhaleHit]:
    if trade.tx_type != "alpha_buy" or trade.tao_rao is None:
        return []
    return _hits(
        event_type="large_buy",
        wallet=trade.coldkey,
        tao_rao=trade.tao_rao,
        alpha_rao=trade.alpha_rao,
        value_tao_rao=trade.tao_rao,
        settings=settings,
        reason="alpha_buy",
        evidence={"formula_version": trade.formula_version, "value_basis": "tao_field"},
        reserve_tao_rao=reserve_tao_rao,
        history_tao_rao=history_tao_rao,
        price_impact=price_impact,
    )


def sell_hits(
    trade: ClassifiedTrade,
    settings: WhaleSettings,
    *,
    reserve_tao_rao: int | None = None,
    history_tao_rao: list[int] | None = None,
    price_impact: Decimal | None = None,
) -> list[WhaleHit]:
    """The value is the TAO paid out, the StakeRemoved TAO field."""
    if trade.tx_type != "alpha_sell" or trade.tao_rao is None:
        return []
    return _hits(
        event_type="large_sell",
        wallet=trade.coldkey,
        tao_rao=trade.tao_rao,
        alpha_rao=trade.alpha_gross_rao,
        value_tao_rao=trade.tao_rao,
        settings=settings,
        reason="alpha_sell",
        evidence={"formula_version": trade.formula_version, "value_basis": "tao_field"},
        reserve_tao_rao=reserve_tao_rao,
        history_tao_rao=history_tao_rao,
        price_impact=price_impact,
    )


def transfer_hits(transfer: Transfer, settings: WhaleSettings) -> list[WhaleHit]:
    return _hits(
        event_type="large_transfer",
        wallet=transfer.source,
        tao_rao=transfer.amount_rao,
        alpha_rao=None,
        value_tao_rao=transfer.amount_rao,
        settings=settings,
        reason="balances_transfer",
        evidence={"to": transfer.destination, "value_basis": "amount"},
    )


def stake_move_hits(attributes: dict, settings: WhaleSettings) -> list[WhaleHit]:
    """Same-subnet StakeAndHotkeyTransferred. The amount is the captured TAO-equivalent."""
    if int(attributes["origin_netuid"]) != int(attributes["destination_netuid"]):
        return []
    amount = int(attributes["amount"])
    return _hits(
        event_type="large_transfer",
        wallet=str(attributes["origin_coldkey"]),
        tao_rao=amount,
        alpha_rao=None,
        value_tao_rao=amount,
        settings=settings,
        reason="same_subnet_stake_move",
        evidence={
            "origin_netuid": int(attributes["origin_netuid"]),
            "destination_netuid": int(attributes["destination_netuid"]),
            "value_basis": "tao_equivalent",
        },
    )


def record_transfer(
    session: Session,
    *,
    block_number: int,
    event_index: int,
    transfer: Transfer,
) -> None:
    _address(session, transfer.source, block_number)
    _address(session, transfer.destination, block_number)
    session.add(
        WalletTransaction(
            block_number=block_number,
            event_index=event_index,
            from_ss58=transfer.source,
            to_ss58=transfer.destination,
            amount_rao=Decimal(transfer.amount_rao),
            transfer_kind="balances_transfer",
        )
    )
    session.flush()


def record_watched_balance(
    session: Session,
    *,
    block_number: int,
    ss58: str,
    free_tao_rao: int | None,
    watched: set[str],
) -> bool:
    if ss58 not in watched or free_tao_rao is None:
        return False
    _address(session, ss58, block_number)
    session.add(
        WalletBalanceSnapshot(
            block_number=block_number,
            ss58=ss58,
            free_tao_rao=Decimal(free_tao_rao),
            source="balances_account",
        )
    )
    session.flush()
    return True


def record_whale(
    session: Session,
    hit: WhaleHit,
    *,
    block_number: int,
    event_index: int,
    event_time: datetime,
    lifecycle_id: int | None,
) -> bool:
    existing = session.scalars(
        select(WhaleEvent).where(
            WhaleEvent.detector == DETECTOR,
            WhaleEvent.block_number == block_number,
            WhaleEvent.event_index == event_index,
            WhaleEvent.threshold_name == hit.threshold_name,
        )
    ).one_or_none()
    if existing is not None:
        return False
    session.add(
        WhaleEvent(
            detector=DETECTOR,
            wallet=hit.wallet,
            lifecycle_id=lifecycle_id,
            block_number=block_number,
            event_index=event_index,
            event_time=event_time,
            event_type=hit.event_type,
            tao_rao=None if hit.tao_rao is None else Decimal(hit.tao_rao),
            alpha_rao=None if hit.alpha_rao is None else Decimal(hit.alpha_rao),
            value_tao_rao=Decimal(hit.value_tao_rao),
            threshold_name=hit.threshold_name,
            threshold_value=hit.threshold_value,
            severity=hit.severity,
            reason=hit.reason,
            evidence=hit.evidence,
        )
    )
    session.flush()
    return True


def _hits(
    *,
    event_type: str,
    wallet: str,
    tao_rao: int | None,
    alpha_rao: int | None,
    value_tao_rao: int,
    settings: WhaleSettings,
    reason: str,
    evidence: dict,
    reserve_tao_rao: int | None = None,
    history_tao_rao: list[int] | None = None,
    price_impact: Decimal | None = None,
) -> list[WhaleHit]:
    return [
        WhaleHit(
            event_type=event_type,
            wallet=wallet,
            tao_rao=tao_rao,
            alpha_rao=alpha_rao,
            value_tao_rao=value_tao_rao,
            threshold_name=name,
            threshold_value=value,
            severity="high",
            reason=reason,
            evidence=evidence,
        )
        for name, value in threshold_hits(
            value_tao_rao,
            settings,
            reserve_tao_rao=reserve_tao_rao,
            history_tao_rao=history_tao_rao,
            price_impact=price_impact,
        )
    ]


def _percentile(values: list[int], percentile: Decimal) -> int:
    ordered = sorted(values)
    rank = int((percentile * len(ordered)).to_integral_value(rounding=ROUND_CEILING))
    rank = min(max(rank, 1), len(ordered))
    return ordered[rank - 1]


def _address(session: Session, ss58: str, block_number: int) -> None:
    row = session.get(WalletAddress, ss58)
    if row is None:
        session.add(WalletAddress(ss58=ss58, first_seen_block=block_number, last_seen_block=block_number))
        return
    row.last_seen_block = block_number
