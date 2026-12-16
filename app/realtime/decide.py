"""Strategy decisions from the Redis bar series.

The strategy objects are the ones the publisher already runs. Both paths call
``evaluate`` on a context built from the same closes, volume, flow, regime, and
holdings, so the action matches.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

from app.realtime.store import FeatureStore
from app.strategy.contracts import (
    CandleBar,
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    StrategyDecision,
    SubnetIdentity,
)
from app.strategy.inputs import contiguous_window

BAR_STRATEGIES = frozenset({"mean_reversion", "momentum", "breakout"})
BLOCK_STRATEGIES = frozenset({"whale"})


def series_context(
    *,
    lifecycle_id: int,
    netuid: int,
    block_number: int,
    block_time: datetime,
    config_hash: str,
    series: tuple[dict[str, int | None], ...],
    regime: str | None,
    held: bool,
    opening_reserve_rao: int | None = None,
    whale_trades: tuple = (),
    input_version: str = "realtime-bar-v1",
) -> StrategyContext:
    closes = tuple(item["close"] for item in series)
    volumes = tuple(item["volume"] for item in series)
    candles = tuple(
        CandleBar(
            source="spot_state",
            high_rao=item["high"],
            low_rao=item["low"],
            close_rao=item["close"],
            volume_rao=item["volume"],
            stale=item["close"] is None,
            block_number=block_number,
        )
        for item in series
    )
    net = None if not series else series[-1]["net"]
    holdings = {lifecycle_id: 1} if held else {}
    identity = SubnetIdentity(
        lifecycle_id=lifecycle_id,
        netuid=netuid,
        mechanism=1,
        market_kind="alpha_amm",
        registered_at_block=0,
        ended_block=None,
        network="finney",
        spec_version=0,
        block_number=block_number,
        block_hash=None,
        event_time=block_time,
        available_at=block_time,
        observed_at=block_time,
        quality="complete",
    )
    market = MarketSnapshot(
        lifecycle_id=lifecycle_id,
        block_number=block_number,
        block_hash=None,
        event_time=block_time,
        available_at=block_time,
        observed_at=block_time,
        source_id="realtime",
        tao_reserve_rao=opening_reserve_rao,
        alpha_reserve_rao=None,
        spot_price_rao=None if not closes else closes[-1],
        fee_rate=None,
        quality="complete",
    )
    return StrategyContext(
        identity=identity,
        market=market,
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=False, observed=True, alpha_rao_by_lifecycle=holdings),
        as_of_block=block_number,
        as_of=block_time,
        config_hash=config_hash,
        input_version=input_version,
        history_bars=len(series),
        finalized=True,
        fresh=True,
        closes_rao=closes,
        volumes_rao=volumes,
        net_flow_rao=net,
        regime=regime,
        whale_trades=tuple(whale_trades),
        opening_reserve_rao=opening_reserve_rao,
        candles=candles,
    )


def prepared_context(strategy, context: StrategyContext) -> StrategyContext:
    """Apply the same lookback trim the publisher uses before evaluate."""
    if strategy.name not in {"momentum", "mean_reversion"}:
        return context
    lookback = int(getattr(strategy, "lookback", 0) or 0)
    if lookback <= 0:
        return context
    closes, volumes, bars = contiguous_window(context.closes_rao, context.volumes_rao, context.candles, lookback)
    return replace(context, closes_rao=closes, volumes_rao=volumes, candles=bars)


def decide(strategy, context: StrategyContext) -> StrategyDecision:
    return strategy.evaluate(prepared_context(strategy, context))


def context_from_store(
    store: FeatureStore,
    *,
    lifecycle_id: int,
    netuid: int,
    block_number: int,
    block_time: datetime | None = None,
    config_hash: str = "",
    regime: str | None = None,
    held: bool = False,
    opening_reserve_rao: int | None = None,
    whale_trades: tuple = (),
) -> StrategyContext:
    return series_context(
        lifecycle_id=lifecycle_id,
        netuid=netuid,
        block_number=block_number,
        block_time=block_time or datetime.now(timezone.utc),
        config_hash=config_hash,
        series=store.bar_series(netuid),
        regime=regime,
        held=held,
        opening_reserve_rao=opening_reserve_rao,
        whale_trades=whale_trades,
    )


def record_from_store(session, store: FeatureStore, block_number: int, *, bar: bool) -> int:
    """Store BUY/SELL/REDUCE from the Redis bars. An existing signal id is left as it is."""
    from sqlalchemy import select

    from app.database.models import Block, MarketRegime, SubnetLifecycle
    from app.database.pool_lookup import OpeningReserveCache
    from app.strategy.contracts import signal_from
    from app.strategy.inputs import load_whales
    from app.strategy.publish import _resolved, _store_signal, research_registry

    block = session.get(Block, int(block_number))
    if block is None:
        return 0
    names = BAR_STRATEGIES if bar else BLOCK_STRATEGIES
    registry = research_registry()
    lifecycles = list(
        session.scalars(
            select(SubnetLifecycle).where(
                SubnetLifecycle.market_kind == "alpha_amm",
                SubnetLifecycle.ended_block.is_(None),
            )
        )
    )
    if not lifecycles:
        return 0
    opening = OpeningReserveCache().get(session, [lifecycle.id for lifecycle in lifecycles], block.block_number)
    whales = load_whales(session, [lifecycle.id for lifecycle in lifecycles], block.block_number)
    moment = datetime.now(timezone.utc)
    stored = 0
    for lifecycle in lifecycles:
        regime = session.scalar(
            select(MarketRegime.label)
            .where(
                MarketRegime.lifecycle_id == lifecycle.id,
                MarketRegime.as_of_block <= block.block_number,
            )
            .order_by(MarketRegime.as_of_block.desc())
            .limit(1)
        )
        reserve = opening.get(lifecycle.id)
        opening_rao = None if reserve is None or reserve[1] is None else int(reserve[1])
        base = context_from_store(
            store,
            lifecycle_id=lifecycle.id,
            netuid=int(lifecycle.netuid),
            block_number=block.block_number,
            block_time=block.block_time,
            regime=None if regime is None else str(regime),
            opening_reserve_rao=opening_rao,
            whale_trades=whales.get(lifecycle.id, ()),
        )
        for name in sorted(names):
            entry = registry._entries.get(name)
            if entry is None:
                continue
            resolved = _resolved(session, name, None)
            if resolved is None or resolved[1] is None:
                continue
            parameters, version_id = resolved
            strategy = entry.strategy
            try:
                config_hash = strategy.validate_config(parameters)
            except Exception:
                continue
            context = prepared_context(strategy, replace(base, config_hash=config_hash))
            decision = strategy.evaluate(context)
            if decision.action not in {"BUY", "SELL", "REDUCE"}:
                continue
            signal = signal_from(strategy.name, strategy.version, context, decision)
            if _store_signal(session, strategy.name, strategy.version, config_hash, signal, context, moment, version_id):
                stored += 1
    return stored


def listen(pubsub, *, stop, on_bar, on_block, fallback, timeout: float) -> int:
    """Read block notices. A quiet timeout still runs the existing pass."""
    waited = 0.0
    while not stop():
        message = pubsub.get_message(timeout=1.0)
        if message and message.get("type") == "message":
            data = message.get("data")
            if isinstance(data, bytes):
                data = data.decode()
            handle_block(json.loads(data), on_bar=on_bar, on_block=on_block)
            waited = 0.0
            continue
        waited += 1.0
        if waited >= float(timeout):
            fallback()
            waited = 0.0
    return 0


def handle_block(payload: dict, *, on_bar, on_block) -> str:
    """Bar strategies run when the block closes their bar. Whale runs on every block."""
    number = int(payload["block"])
    if payload.get("bar_closed"):
        on_bar(number)
        on_block(number)
        return "bar"
    on_block(number)
    return "block"
