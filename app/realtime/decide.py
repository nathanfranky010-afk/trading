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
        series=store.bar_series(netuid, as_of_block=block_number),
        regime=regime,
        held=held,
        opening_reserve_rao=opening_reserve_rao,
        whale_trades=whale_trades,
    )


def record_from_store(session, store: FeatureStore, block_number: int, *, bar: bool, publisher=None) -> int:
    """Wake `publish` for the decisions it would make now.

    The notice block is not a decision block. Coverage, the closed 5-minute
    bar, and the decision block are the publisher's, so this cannot write a
    signal at a block the scheduled pass would skip.
    """
    del store, block_number, bar
    from app.realtime.latency import note
    from app.strategy.publish import publish, research_registry

    result = publish(session, research_registry(), publisher=publisher)
    if result.decision_block is not None:
        note(int(result.decision_block), "evaluated")
        if result.stored:
            note(int(result.decision_block), "published")
    return int(result.stored)


def listen(pubsub, *, stop, on_bar, on_block, fallback, timeout: float, clock=None, sleep=None) -> int:
    """Read block notices. The scheduled pass still runs on its own clock.

    A block notice arrives about every 12 seconds. That must not postpone the
    existing publisher pass. While Redis is down the wait backs off, the
    warning is logged once per outage, and the scheduled pass stays on its clock.
    """
    import logging
    import time

    log = logging.getLogger("btis.realtime")
    now = time.monotonic if clock is None else clock
    pause = time.sleep if sleep is None else sleep
    limit = float(timeout)
    next_fallback = now() + limit
    delay = 1.0
    warned = False
    while not stop():
        try:
            message = pubsub.get_message(timeout=1.0)
        except Exception as exc:
            if not warned:
                log.warning("block notice wait failed; using the scheduled pass: %s", type(exc).__name__)
                warned = True
            if now() >= next_fallback:
                fallback()
                next_fallback = now() + limit
            remaining = min(delay, limit)
            waited = 0.0
            while waited < remaining and not stop():
                step = min(1.0, remaining - waited)
                pause(step)
                waited += step
            delay = min(delay * 2, limit)
            continue
        warned = False
        delay = 1.0
        if message and message.get("type") == "message":
            data = message.get("data")
            if isinstance(data, bytes):
                data = data.decode()
            handle_block(json.loads(data), on_bar=on_bar, on_block=on_block)
        if now() >= next_fallback:
            fallback()
            next_fallback = now() + float(timeout)
    return 0


def handle_block(payload: dict, *, on_bar, on_block) -> str:
    """A bar close runs the publisher pass. Any other block runs whale only."""
    number = int(payload["block"])
    if payload.get("bar_closed"):
        on_bar(number)
        return "bar"
    on_block(number)
    return "block"
