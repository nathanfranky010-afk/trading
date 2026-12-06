"""Block-pinned inputs for the publisher. A missing measurement stays missing.

Nothing here changes a strategy threshold. execution_enabled stays false.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.analytics.scoring import SCORE_VERSION
from app.database.models import Block, MarketTransaction, WhaleEvent
from app.database.models.btas import ScoreComponent
from app.database.models.btps import PaperAccount, PaperSnapshot
from app.strategy.contracts import (
    FlowTrade,
    FusionFactor,
    PortfolioSnapshot,
    RotationCandidate,
    WhaleTrade,
)

FUSION_FROM_SCORE = {
    "price_momentum": "price_momentum",
    "capital_flow": "capital_flow",
    "whale_behavior": "whale_behavior",
    "volume": "trading_volume",
    "liquidity": "liquidity",
}
WHALE_KINDS = {"large_buy": "alpha_buy", "large_sell": "alpha_sell"}
# Analytics writes sideways. Mean reversion asks for range_bound. The map is off
# until the owner turns strategy_publisher.regime_map_enabled on.
DEFAULT_REGIME_MAP = {"sideways": "range_bound"}


def choose_holdings_account(accounts: tuple[tuple[int, str, str], ...], configured: str | None) -> int | None:
    """One real-time paper account. Several unnamed accounts stay unobserved."""
    if configured:
        for account_id, name, _mode in accounts:
            if name == configured:
                return account_id
        return None
    live = [account_id for account_id, _name, mode in accounts if mode == "REALTIME_PAPER"]
    if len(live) == 1:
        return live[0]
    return None


def holdings_at(snapshots: tuple[tuple[int | None, dict], ...], block: int) -> PortfolioSnapshot:
    """Latest snapshot at or before `block`. A later snapshot is not visible. No row stays unobserved."""
    chosen: tuple[int, dict] | None = None
    for block_number, holdings in snapshots:
        if block_number is None or block_number > block:
            continue
        if chosen is None or block_number >= chosen[0]:
            chosen = (block_number, holdings)
    if chosen is None:
        return PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None)
    book: dict[int, int] = {}
    for key, value in chosen[1].items():
        try:
            amount = int(value)
            lifecycle_id = int(key)
        except (TypeError, ValueError):
            continue
        if amount != value and not isinstance(value, int):
            continue
        book[lifecycle_id] = amount
    return PortfolioSnapshot(synthetic=False, observed=True, alpha_rao_by_lifecycle=book)


def whale_trades(events: tuple[tuple[int | None, int, str, str | None, int | None, int | None], ...], lifecycle_id: int, block: int) -> tuple[WhaleTrade, ...]:
    """large_buy and large_sell at or before the pin. A transfer is not a trade. Amounts that are not whole rao stay missing."""
    rows: list[WhaleTrade] = []
    for event_lifecycle, event_block, event_type, wallet, event_index, tao in events:
        if event_lifecycle != lifecycle_id or event_block > block:
            continue
        kind = WHALE_KINDS.get(event_type)
        if kind is None or event_index is None:
            continue
        rows.append(
            WhaleTrade(
                kind=kind,
                coldkey=wallet or "",
                event_index=event_index,
                tao_net_rao=tao,
                tao_gross_rao=tao,
                failed=False,
            )
        )
    return tuple(rows)


def window_trades(
    trades: tuple[tuple[int, int, datetime, str, int | None, int | None], ...],
    *,
    lifecycle_id: int,
    block: int,
    start: datetime,
    end: datetime,
) -> tuple[FlowTrade, ...]:
    """Classified buys and sells whose block is inside the finished window and not after the pin."""
    kept: list[FlowTrade] = []
    for trade_lifecycle, trade_block, trade_time, kind, tao_net, tao_gross in trades:
        if trade_lifecycle != lifecycle_id or trade_block > block:
            continue
        if trade_time < start or trade_time >= end:
            continue
        if kind not in {"alpha_buy", "alpha_sell"}:
            continue
        kept.append(FlowTrade(kind=kind, tao_net_rao=tao_net, tao_gross_rao=tao_gross, event_index=trade_block))
    return tuple(kept)


def fusion_factors(scores: dict[str, Decimal | None], technical: Decimal | None = None) -> tuple[FusionFactor, ...]:
    """Score components are already 0–100. RSI supplies technical. A missing name stays None."""
    return tuple(FusionFactor(name, scores.get(source)) for name, source in FUSION_FROM_SCORE.items()) + (
        FusionFactor("technical", technical),
    )


def rotation_candidate(
    lifecycle_id: int,
    netuid: int,
    market_kind: str,
    ended_block: int | None,
    *,
    relative_strength: Decimal | None,
    flow_ratio: Decimal | None,
    volume_rao: int | None,
    entry_cost_rao: int | None = None,
    exit_cost_rao: int | None = None,
    advantage_rao: int | None = None,
    risk_penalty: Decimal | None = None,
) -> RotationCandidate:
    """A cost that was not stored stays missing. None is not replaced with zero."""
    return RotationCandidate(
        lifecycle_id=lifecycle_id,
        netuid=netuid,
        market_kind=market_kind,
        ended_block=ended_block,
        reused=False,
        inferred=False,
        relative_strength=relative_strength,
        flow_ratio=flow_ratio,
        volume_rao=volume_rao,
        entry_cost_rao=entry_cost_rao,
        exit_cost_rao=exit_cost_rao,
        advantage_rao=advantage_rao,
        risk_penalty=risk_penalty,
    )


def flow_ratio(net_rao: int | None, opening_rao: int | None) -> Decimal | None:
    if net_rao is None or opening_rao in (None, 0):
        return None
    return Decimal(net_rao) / Decimal(int(opening_rao))


def contiguous_window(
    closes: tuple[int | None, ...],
    volumes: tuple[int | None, ...],
    candles: tuple,
    lookback: int,
) -> tuple[tuple[int | None, ...], tuple[int | None, ...], tuple]:
    """The newest run of closes, capped at lookback. A missing close is not replaced."""
    if lookback < 1 or not closes:
        return closes, volumes, candles
    if closes[-1] is None:
        start = max(0, len(closes) - lookback)
        return closes[start:], volumes[start:], candles[start:]
    start = len(closes)
    while start > 0 and closes[start - 1] is not None and len(closes) - (start - 1) <= lookback:
        start -= 1
    return closes[start:], volumes[start:], candles[start:]


def map_regime_label(label: str | None, mapping: dict[str, str], *, enabled: bool) -> str | None:
    """Off leaves the stored label alone, including sideways."""
    if label is None or not enabled:
        return label
    return mapping.get(label, label)


def map_regime_observation(
    label: str | None,
    *,
    reason: str | None,
    trend_t: Decimal | None,
    volatility: str | None,
    mapping: dict[str, str],
    enabled: bool,
    max_abs_t: Decimal,
) -> tuple[str | None, str | None]:
    """Rewrite a stored label only when the map is on and the evidence supports it.

    `ambiguous_trend` is a measured t-stat between the flat and trend cutoffs, with
    volatility that was not high. That is the range the sideways rule did not claim.
    A missing t, a missing reason, a stale spot, or thin history stays `uncertain`.
    The note is what the signal stores. The map off leaves the label and the note empty.
    """
    if label is None or not enabled:
        return label, None
    effective = label
    note: str | None = None
    if label == "uncertain":
        if reason == "ambiguous_trend" and trend_t is not None and volatility != "high" and abs(trend_t) < max_abs_t:
            effective = "sideways"
            note = f"ambiguous_trend:t={trend_t}"
        else:
            why = reason or "missing_evidence"
            if reason == "ambiguous_trend" and trend_t is None:
                why = "missing_evidence"
            elif reason == "ambiguous_trend" and volatility == "high":
                why = "high_volatility"
            elif reason == "ambiguous_trend" and trend_t is not None and abs(trend_t) >= max_abs_t:
                why = "trend_t"
            return label, f"not_mapped:{why}"
    mapped = mapping.get(effective, effective)
    if note is None and mapped != label:
        note = label
    elif note is None:
        note = f"kept:{label}"
    return mapped, note


def load_portfolio(session: Session, block: int, account_name: str | None) -> PortfolioSnapshot:
    accounts = tuple(
        (int(row.id), row.name, row.mode or "")
        for row in session.scalars(select(PaperAccount))
    )
    account_id = choose_holdings_account(accounts, account_name)
    if account_id is None:
        return PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None)
    row = session.scalars(
        select(PaperSnapshot)
        .where(
            PaperSnapshot.account_id == account_id,
            PaperSnapshot.block_number.is_not(None),
            PaperSnapshot.block_number <= block,
        )
        .order_by(PaperSnapshot.block_number.desc(), PaperSnapshot.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None)
    return holdings_at(((row.block_number, dict(row.holdings_rao or {})),), block)


def load_whales(session: Session, lifecycle_ids: list[int], block: int) -> dict[int, tuple[WhaleTrade, ...]]:
    if not lifecycle_ids:
        return {}
    events = tuple(
        (row.lifecycle_id, row.block_number, row.event_type, row.wallet, row.event_index, _whole(row.tao_rao))
        for row in session.scalars(
            select(WhaleEvent).where(
                WhaleEvent.lifecycle_id.in_(lifecycle_ids),
                WhaleEvent.block_number.is_not(None),
                WhaleEvent.block_number <= block,
            )
        )
        if row.lifecycle_id is not None and row.block_number is not None
    )
    return {lifecycle_id: whale_trades(events, lifecycle_id, block) for lifecycle_id in lifecycle_ids}


def load_market_trades(
    session: Session, lifecycle_ids: list[int], block: int, *, not_before: datetime
) -> tuple[tuple[int, int, datetime, str, int | None, int | None], ...]:
    """Buys and sells in the recent flow windows. A block after the pin is not read."""
    if not lifecycle_ids:
        return ()
    rows = session.execute(
        select(
            MarketTransaction.lifecycle_id,
            MarketTransaction.block_number,
            Block.block_time,
            MarketTransaction.tx_type,
            MarketTransaction.tao_rao,
            MarketTransaction.tao_gross_rao,
        )
        .join(Block, Block.block_number == MarketTransaction.block_number)
        .where(
            MarketTransaction.lifecycle_id.in_(lifecycle_ids),
            MarketTransaction.block_number <= block,
            MarketTransaction.tx_type.in_(("alpha_buy", "alpha_sell")),
            Block.block_time >= not_before,
        )
    ).all()
    return tuple(
        (int(lifecycle_id), int(number), moment, kind, _whole(net), _whole(gross))
        for lifecycle_id, number, moment, kind, net, gross in rows
    )


def load_fusion(session: Session, lifecycle_ids: list[int], block: int) -> dict[int, tuple[FusionFactor, ...]]:
    if not lifecycle_ids:
        return {}
    latest = (
        select(ScoreComponent.lifecycle_id, func.max(ScoreComponent.as_of_block).label("as_of"))
        .where(
            ScoreComponent.lifecycle_id.in_(lifecycle_ids),
            ScoreComponent.as_of_block <= block,
            ScoreComponent.score_version == SCORE_VERSION,
        )
        .group_by(ScoreComponent.lifecycle_id)
        .subquery()
    )
    rows = session.scalars(
        select(ScoreComponent).join(
            latest,
            and_(
                ScoreComponent.lifecycle_id == latest.c.lifecycle_id,
                ScoreComponent.as_of_block == latest.c.as_of,
                ScoreComponent.score_version == SCORE_VERSION,
            ),
        )
    ).all()
    grouped: dict[int, dict[str, Decimal | None]] = {}
    for row in rows:
        grouped.setdefault(row.lifecycle_id, {})[row.factor] = row.factor_score
    return {lifecycle_id: fusion_factors(grouped.get(lifecycle_id, {})) for lifecycle_id in lifecycle_ids}


def _whole(value: Decimal | None) -> int | None:
    if value is None:
        return None
    integral = value.to_integral_value()
    if integral != value:
        return None
    return int(integral)


def window_end(start: datetime, interval: str) -> datetime:
    if interval == "15m":
        return start + timedelta(minutes=15)
    if interval == "1h":
        return start + timedelta(hours=1)
    return start + timedelta(hours=4)
