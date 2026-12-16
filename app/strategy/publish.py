"""Evaluate stored lifecycles. No signal and no checkpoint are written without `live_blocks`."""

from __future__ import annotations

import logging
import os
import resource
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models import (
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    LiquidityEstimate,
    MarketCandle,
    MarketRegime,
    SubnetLifecycle,
    SubnetPoolSnapshot,
    SystemHealth,
)
from app.database.pool_lookup import OpeningReserveCache, latest_snapshots
from app.database.models.btss import (
    SignalFactor,
    SignalHistory,
    Strategy,
    StrategyCheckpoint,
    StrategyRun,
    StrategySignal,
    StrategyVersion,
)
from app.strategy.baselines import BuyAndHold, HoldTao
from app.strategy.measurement_store import correlation_pairs, remember_rotation, technical_by_lifecycle
from app.strategy.measurements import shared_closes, split_prices
from app.strategy.inputs import (
    contiguous_window,
    flow_ratio,
    load_fusion,
    load_market_trades,
    load_portfolio,
    load_whales,
    map_regime_observation,
    rotation_candidate,
    window_end,
    window_trades,
)
from app.strategy.breakout import BreakoutStrategy
from app.strategy.capital_flow import CapitalFlowStrategy
from app.strategy.contracts import (
    CandleBar,
    FlowWindow,
    MarketSnapshot,
    PortfolioSnapshot,
    QuoteEstimate,
    FusionFactor,
    RegimeObservation,
    RotationCandidate,
    StrategyContext,
    SubnetIdentity,
)
from app.strategy.coverage import BAR, BAR_INTERVAL, HISTORY_STREAMS, closed_starts, coverage_limit, next_decisions
from app.workers.catchup import (
    CatchupPolicy,
    lookback_span,
    parse_held_head,
    policy_from_env,
    retained_blocks,
    skip_note,
    skip_watermark,
    stored_block_at_or_before,
)

PROCESS = "strategies"
from app.strategy.fusion import FusionStrategy
from app.strategy.liquidity import LiquidityStrategy
from app.strategy.mean_reversion import MeanReversionStrategy
from app.strategy.ml import MachineLearningStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.regime import RegimeFilter
from app.strategy.configuration import load_configuration, load_version
from app.strategy.lineage import selected_configuration
from app.strategy.validation import approved_version_ids
from app.strategy.registry import CONSUMER, Registry
from app.strategy.relative_value import RelativeValueStrategy
from app.strategy.rotation import RotationStrategy
from app.strategy.whale import WhaleStrategy

INGESTION_STREAM = "live_blocks"
INPUT_VERSION = "btss-publish-v5"
FLOW_WINDOWS = ("15m", "1h")
# A decision is the first block after a bar ends, so the next bar has already started.
# Reread that trailing window or a bar closed since the last read is never stored.
CANDLE_TRAIL = BAR * 3
FLOW_TRAIL = timedelta(hours=3)
REFRESH_SECONDS = 6 * 60 * 60
REFRESH_PASSES = 360
BLOCK_SECONDS = 12
HISTORY_FLOOR_BARS = 64
_WINDOW_NAMES = ("momentum", "mean_reversion", "breakout", "whale", "regime", "relative_value")


def _positive_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if raw.isdigit() and int(raw) >= 1:
        return int(raw)
    return default


def history_bar_count(session: Session | None = None, publisher=None) -> int:
    """Bars the cache keeps. The floor matches the backtest history window.

    Built-in defaults, saved version 0 or the selected version, and enabled
    challengers all count. Relative value adds the publisher training and
    evaluation windows. `BTIS_STRATEGY_HISTORY_RETENTION_SECONDS` still replaces
    the resulting span in `history_retention`.
    """
    training = 48 if publisher is None else int(publisher.training_bars)
    evaluation = 12 if publisher is None else int(publisher.eval_bars)
    bars = max(
        HISTORY_FLOOR_BARS,
        MomentumStrategy().lookback,
        MeanReversionStrategy().lookback,
        BreakoutStrategy().lookback,
        WhaleStrategy().price_window_bars,
        RegimeFilter().label_window_bars,
        training + evaluation,
    )
    if session is not None:
        bars = max(bars, _saved_strategy_bars(session, publisher))
    return bars


def history_retention(session: Session | None = None, publisher=None) -> timedelta:
    """How long a bar stays in the cache. The first read uses the same cutoff."""
    span = max(BAR * (history_bar_count(session, publisher) + 1), FLOW_TRAIL)
    return timedelta(seconds=_positive_env("BTIS_STRATEGY_HISTORY_RETENTION_SECONDS", int(span.total_seconds())))


def _saved_strategy_bars(session: Session, publisher) -> int:
    try:
        with session.begin_nested():
            return _saved_strategy_bars_from(session, publisher)
    except SQLAlchemyError:
        return 0


def _saved_strategy_bars_from(session: Session, publisher) -> int:
    best = 0
    enabled = publisher is not None and bool(publisher.challengers_enabled)
    limit = 0 if publisher is None else int(publisher.max_challengers)
    for name in _WINDOW_NAMES:
        try:
            selected = selected_configuration(session, name)
        except ConfigError:
            selected = None
        selected_id = None
        if selected is not None:
            selected_id = selected.version_id
            best = max(best, _bars_for(name, dict(selected.normalized.parameters)))
        else:
            try:
                stored = load_configuration(session, name)
            except ConfigError:
                stored = None
            if stored is not None:
                best = max(best, _bars_for(name, dict(stored.normalized.parameters)))
        if enabled:
            for parameters, _version_id in _challengers(session, name, selected_id, limit):
                best = max(best, _bars_for(name, parameters))
    return best


def _bars_for(name: str, parameters: dict[str, object]) -> int:
    strategy = {
        "momentum": MomentumStrategy,
        "mean_reversion": MeanReversionStrategy,
        "breakout": BreakoutStrategy,
        "whale": WhaleStrategy,
        "regime": RegimeFilter,
        "relative_value": RelativeValueStrategy,
    }[name]()
    try:
        strategy.validate_config(parameters)
    except (ConfigError, TypeError, ValueError):
        return 0
    return max(
        int(getattr(strategy, "lookback", 0) or 0),
        int(getattr(strategy, "price_window_bars", 0) or 0),
        int(getattr(strategy, "label_window_bars", 0) or 0),
    )


def _publisher_settings():
    """Publisher settings for one pass. Callers load this once, not once per block."""
    from app.config.loader import load_config

    return load_config(require_database=False).strategy_publisher


def research_registry() -> Registry:
    """Register rules whose empty config validates. A rejected config is left out."""
    registry = Registry()
    for strategy in (
        HoldTao(),
        BuyAndHold(),
        MomentumStrategy(),
        MeanReversionStrategy(),
        BreakoutStrategy(),
        CapitalFlowStrategy(),
        WhaleStrategy(),
        LiquidityStrategy(),
        RotationStrategy(),
        RelativeValueStrategy(),
        RegimeFilter(),
        FusionStrategy(),
        MachineLearningStrategy(),
    ):
        try:
            strategy.validate_config({})
        except ConfigError:
            continue
        registry.register(strategy, "RESEARCH")
    return registry


class StrategyInterrupted(Exception):
    """SIGTERM or SIGINT arrived before the pass committed. Nothing from this pass is kept."""


@dataclass(frozen=True)
class PublishResult:
    stored: int
    status: str
    decision_block: int | None
    watermark_block: int | None
    ingestion_block: int | None
    lag_blocks: int | None
    rejected: int
    skipped_blocks: int = 0


def publish(
    session: Session,
    registry: Registry,
    updated_at: datetime | None = None,
    stop=None,
    catchup: CatchupPolicy | None = None,
    history_cache: HistoryCache | None = None,
    publisher=None,
) -> PublishResult:
    """Store signals for decisions at or before the analytics checkpoints.

    The watermark moves only through decisions this pass finishes. A pass that
    stores nothing does not create the first checkpoint. A later pass that is
    already at the coverage block does not move it. When the coverage block is
    further ahead than the configured max lag, an existing watermark jumps
    forward. The skipped blocks get no signals. `stop` raises
    `StrategyInterrupted` between decisions so the caller can roll back.
    """
    ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if ingestion is None or ingestion.last_block is None:
        _health(session, None, None, None, "no_ingestion")
        return PublishResult(0, "no_ingestion", None, None, None, None, 0)
    analytics = {
        name: None if (row := session.get(CollectionCheckpoint, name)) is None else row.last_block
        for name in HISTORY_STREAMS
    }
    from app.collectors.segments import segment_at

    segment, _found = segment_at(session, ingestion.last_block)
    bounds = None if segment is None else (segment.first, segment.last)
    limit = coverage_limit(ingestion.last_block, analytics, bounds)
    if limit is None:
        reason = "warmup_unverified" if segment is None or any(analytics[name] is None for name in HISTORY_STREAMS) else "outside_segment"
        _health(session, ingestion.last_block, None, None, reason)
        return PublishResult(0, reason, None, None, ingestion.last_block, None, 0)
    coverage = _decision_block(session, limit)
    if coverage is None or coverage.block_number > ingestion.last_block:
        _health(session, ingestion.last_block, None, None, "no_coverage_block")
        return PublishResult(0, "no_coverage_block", None, None, ingestion.last_block, None, 0)
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    watermark = None if checkpoint is None else checkpoint.watermark_block
    if segment is not None and watermark is not None and watermark < segment.first:
        watermark = None
    moment = updated_at or datetime.now(timezone.utc)
    policy = catchup if catchup is not None else policy_from_env("STRATEGIES")
    watermark, skipped, skipped_note = _catch_up(session, watermark, coverage, policy, moment)
    if watermark is not None and coverage.block_number <= watermark:
        lag = ingestion.last_block - watermark
        _health(session, ingestion.last_block, watermark, lag, skipped_note)
        return PublishResult(0, "up_to_date", coverage.block_number, watermark, ingestion.last_block, lag, 0, skipped)
    decisions = _pending_decisions(session, watermark, coverage)
    if not decisions:
        lag = None if watermark is None else ingestion.last_block - watermark
        _health(session, ingestion.last_block, watermark, lag, skipped_note)
        return PublishResult(0, "waiting_for_bar", coverage.block_number, watermark, ingestion.last_block, lag, 0, skipped)
    ready_at = _ready_at(session, coverage, policy.warmup) if skipped else None
    lifecycles = [
        lifecycle
        for lifecycle in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.market_kind == "alpha_amm"))
        if lifecycle.ended_block is None and lifecycle.mechanism is not None
    ]
    stored = 0
    rejected = 0
    completed: int | None = None
    # The earliest observed reserve stays the opening reserve on later blocks.
    opening_cache = OpeningReserveCache()
    history = history_cache if history_cache is not None else HistoryCache()
    history.note_pass(moment)
    if publisher is None:
        publisher = _publisher_settings()
    for number in decisions:
        if stop is not None and stop():
            raise StrategyInterrupted()
        block = session.get(Block, number)
        if block is None or block.block_number > coverage.block_number:
            break
        if skipped and (ready_at is None or block.block_time < ready_at):
            completed = block.block_number
            continue
        stored_here, rejected_here = _evaluate_block(
            session,
            registry,
            lifecycles,
            block,
            moment,
            opening_cache=opening_cache,
            history_cache=history,
            publisher=publisher,
        )
        stored += stored_here
        rejected += rejected_here
        completed = block.block_number
    if completed is not None and (stored or checkpoint is not None):
        _mark(session, completed, moment)
        watermark = completed
    lag = None if watermark is None else ingestion.last_block - watermark
    error = None if rejected == 0 else f"rejected:{rejected}"
    if skipped_note is not None:
        error = skipped_note if error is None else f"{error} {skipped_note}"
    _health(session, ingestion.last_block, watermark, lag, error)
    session.flush()
    held = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if held is None or held.last_block != ingestion.last_block:
        raise RuntimeError("strategy publish changed the ingestion checkpoint")
    return PublishResult(
        stored,
        "evaluated" if completed is not None else "no_decision",
        completed,
        watermark,
        ingestion.last_block,
        lag,
        rejected,
        skipped,
    )


def _catch_up(
    session: Session,
    watermark: int | None,
    coverage: Block,
    policy: CatchupPolicy,
    moment: datetime,
) -> tuple[int | None, int, str | None]:
    """Move an existing watermark forward. The gap is not evaluated."""
    if watermark is None:
        return None, 0, None
    target = skip_watermark(watermark, coverage.block_number, policy, held_head=parse_held_head(_latest_note(session)))
    if target is None:
        return watermark, 0, None
    ready = _first_ready_block(session, watermark, coverage, policy.warmup)
    if ready is not None and ready > target + 1:
        target = ready - 1
    snapped = stored_block_at_or_before(session, target)
    if snapped is None or snapped <= watermark or snapped >= coverage.block_number:
        return watermark, 0, None
    count = snapped - watermark
    note = skip_note(count, watermark + 1, snapped, coverage.block_number)
    logging.getLogger("btis.workers").info(
        "skipped %s blocks %s through %s; watermark %s; retained %s; lookback %s; head %s",
        count,
        watermark + 1,
        snapped,
        snapped,
        retained_blocks(policy),
        policy.warmup,
        coverage.block_number,
    )
    _mark(session, snapped, moment)
    return snapped, count, note


def _latest_note(session: Session) -> str | None:
    return session.scalars(
        select(SystemHealth.last_error).where(SystemHealth.process == PROCESS).order_by(SystemHealth.sampled_at.desc()).limit(1)
    ).first()


def _ready_at(session: Session, head: Block, warmup: int) -> datetime | None:
    """Earliest decision time whose lookback is inside stored 5-minute candles.

    A candle from before a skipped gap does not make a later decision warm.
    The lookback has to reach a candle within one bar of its start.
    """
    span = lookback_span(warmup)
    boundary = head.block_time - span
    candles = (MarketCandle.interval == BAR_INTERVAL, MarketCandle.candle_basis == "spot_state")
    edge = session.scalar(
        select(func.max(MarketCandle.bucket_start)).where(*candles, MarketCandle.bucket_start <= boundary)
    )
    if edge is not None and edge >= boundary - BAR:
        return boundary
    opened = session.scalar(
        select(func.min(MarketCandle.bucket_start)).where(
            *candles,
            MarketCandle.bucket_start > (boundary if edge is None else edge),
        )
    )
    if opened is None:
        return None
    return opened + span


def _first_ready_block(session: Session, watermark: int, head: Block, warmup: int) -> int | None:
    ready_at = _ready_at(session, head, warmup)
    if ready_at is None:
        return None
    found = session.scalars(
        select(Block.block_number)
        .where(Block.block_number > watermark, Block.block_number < head.block_number, Block.block_time >= ready_at)
        .order_by(Block.block_number)
        .limit(1)
    ).first()
    return None if found is None else int(found)


def _pending_decisions(session: Session, watermark: int | None, coverage: Block) -> tuple[int, ...]:
    if watermark is None:
        return next_decisions(
            watermark=None,
            limit_block=coverage.block_number,
            limit_time=coverage.block_time,
            blocks=(),
            bar_ends=(),
        )
    prior = session.get(Block, watermark)
    if prior is None:
        return ()
    blocks = session.execute(
        select(Block.block_number, Block.block_time)
        .where(Block.block_number > watermark, Block.block_number <= coverage.block_number)
        .order_by(Block.block_number)
    ).all()
    starts = session.scalars(
        select(MarketCandle.bucket_start)
        .where(
            MarketCandle.interval == BAR_INTERVAL,
            MarketCandle.candle_basis == "spot_state",
            MarketCandle.bucket_start > prior.block_time - BAR,
            MarketCandle.bucket_start <= coverage.block_time,
        )
        .distinct()
    )
    ends = tuple(start + BAR for start in starts if prior.block_time < start + BAR <= coverage.block_time)
    return next_decisions(
        watermark=watermark,
        limit_block=coverage.block_number,
        limit_time=coverage.block_time,
        blocks=tuple((int(number), moment) for number, moment in blocks),
        bar_ends=ends,
    )


def _evaluate_block(
    session,
    registry,
    lifecycles,
    block: Block,
    moment: datetime,
    *,
    only: str | None = None,
    input_version: str = INPUT_VERSION,
    pinned_version_id: int | None = None,
    max_price_impact: Decimal | None = None,
    opening_cache: OpeningReserveCache | None = None,
    history_cache: HistoryCache | None = None,
    publisher=None,
) -> tuple[int, int]:
    if publisher is None:
        publisher = _publisher_settings()
    lifecycle_ids = [lifecycle.id for lifecycle in lifecycles]
    history = _load_history(session, lifecycle_ids, block, opening_cache, history_cache, publisher)
    portfolio = load_portfolio(session, block.block_number, publisher.holdings_account or None)
    whales = load_whales(session, lifecycle_ids, block.block_number)
    market_trades = load_market_trades(
        session, lifecycle_ids, block.block_number, not_before=block.block_time - timedelta(hours=2)
    )
    fusion = load_fusion(session, lifecycle_ids, block.block_number)
    technical = technical_by_lifecycle(session, lifecycle_ids, block.block_number)
    rotation = remember_rotation(session, lifecycle_ids, block.block_number, publisher.reference_size_tao)
    pairs = _pairs(session, publisher, block.block_number)
    frames = {
        lifecycle.id: _subnet_frame(
            lifecycle.id,
            history,
            block,
            regime_map=publisher.regime_map,
            regime_map_enabled=publisher.regime_map_enabled,
            regime_uncertain_max_abs_t=publisher.regime_uncertain_max_abs_t,
            market_trades=market_trades,
        )
        for lifecycle in lifecycles
    }
    rotation_rows = _rotation_universe(lifecycles, history, block, rotation, frames)
    stored = 0
    rejected = 0
    log = logging.getLogger("btis.workers")
    strategies = [
        registry._entries[name].strategy
        for name in sorted(registry._entries)
        if only is None or name == only
    ]
    if only in (None, "liquidity") and "liquidity" not in registry._entries and _liquidity_requested(session, pinned_version_id):
        strategies.append(LiquidityStrategy())
    for strategy in strategies:
        resolved = _resolved(session, strategy.name, pinned_version_id)
        if resolved is None:
            continue
        versions = [resolved]
        if publisher.challengers_enabled and pinned_version_id is None:
            versions.extend(_challengers(session, strategy.name, resolved[1], publisher.max_challengers))
        for parameters, version_id in versions:
            try:
                config_hash = strategy.validate_config(parameters)
            except ConfigError:
                rejected += 1
                log.warning("strategy %s rejected at block %s: ConfigError", strategy.name, block.block_number)
                continue
            for lifecycle in lifecycles:
                pool = history.pools.get(lifecycle.id)
                if pool is None:
                    continue
                context = _decision_context(
                    lifecycle,
                    block,
                    pool,
                    config_hash,
                    history,
                    input_version=input_version,
                    portfolio=portfolio,
                    whale_rows=whales.get(lifecycle.id, ()),
                    market_trades=market_trades,
                    fusion_rows=_with_technical(fusion.get(lifecycle.id, ()), technical.get(lifecycle.id)),
                    rotation=rotation,
                    universe=lifecycles,
                    regime_map=publisher.regime_map,
                    regime_map_enabled=publisher.regime_map_enabled,
                    regime_uncertain_max_abs_t=publisher.regime_uncertain_max_abs_t,
                    frame=frames[lifecycle.id],
                    rotation_candidates=rotation_rows,
                )
                if strategy.name in {"momentum", "mean_reversion"}:
                    lookback = int(getattr(strategy, "lookback", 0) or 0)
                    if lookback > 0:
                        closes, volumes, bars = contiguous_window(
                            context.closes_rao, context.volumes_rao, context.candles, lookback
                        )
                        context = replace(context, closes_rao=closes, volumes_rao=volumes, candles=bars)
                if strategy.name == "rotation":
                    context = replace(context, evaluation_interval=strategy.interval)
                if max_price_impact is not None:
                    context = replace(context, max_price_impact=max_price_impact)
                if strategy.name == "relative_value":
                    legs = _relative_legs(history, lifecycle.id, pairs, block, publisher, frames)
                    if legs is not None:
                        context = replace(
                            context,
                            training_a=legs[0],
                            training_b=legs[1],
                            eval_a=legs[2],
                            eval_b=legs[3],
                        )
                targets: tuple[str | None, ...] = (None,)
                if strategy.name == "regime":
                    targets = tuple(sorted(getattr(strategy, "allowed", {}))) or (None,)
                for target in targets:
                    targeted = context if target is None else replace(context, target_strategy=target)
                    stored, rejected = _store_one(
                        session,
                        registry,
                        strategy,
                        parameters,
                        config_hash,
                        targeted,
                        moment,
                        version_id,
                        stored,
                        rejected,
                        log,
                        block,
                    )
    return stored, rejected


def _store_one(session, registry, strategy, parameters, config_hash, context, moment, version_id, stored, rejected, log, block) -> tuple[int, int]:
    try:
        signal = _evaluate_strategy(registry, strategy, parameters, context)
    except Exception as exc:
        rejected += 1
        log.warning(
            "strategy %s rejected at block %s: %s",
            strategy.name,
            block.block_number,
            type(exc).__name__,
        )
        return stored, rejected
    if signal is None:
        return stored, rejected
    if not _entry_allowed(session, strategy.name, strategy.version, version_id, signal.decision.action):
        return stored, rejected
    if _store_signal(session, strategy.name, strategy.version, config_hash, signal, context, moment, version_id):
        stored += 1
        from app.realtime.policy import try_inline

        if signal.decision.action in {"BUY", "SELL", "REDUCE"}:
            try_inline(session, signal.signal_id, version_id, moment)
    return stored, rejected


def _health(session: Session, ingestion: int | None, watermark: int | None, lag: int | None, error: str | None) -> None:
    session.add(
        SystemHealth(
            process=PROCESS,
            sampled_at=datetime.now(timezone.utc),
            finalized_height=ingestion,
            committed_height=watermark,
            lag_blocks=lag,
            database_ok=True,
            rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            last_error=error,
        )
    )


def _mark(session: Session, block: int, updated_at: datetime) -> None:
    row = session.get(StrategyCheckpoint, CONSUMER)
    if row is None:
        session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=block, updated_at=updated_at))
        return
    row.watermark_block = block
    row.updated_at = updated_at


def _decision_block(session: Session, limit: int) -> Block | None:
    row = session.get(Block, limit)
    if row is not None:
        return row
    return session.scalars(select(Block).where(Block.block_number <= limit).order_by(Block.block_number.desc())).first()


@dataclass(frozen=True)
class _SubnetFrame:
    """Derived series for one subnet at one bar. Tuples are shared and not mutated."""

    starts: tuple[datetime, ...]
    closes_rao: tuple[int | None, ...]
    volumes_rao: tuple[int | None, ...]
    candles: tuple[CandleBar, ...]
    net_flow_rao: int | None
    regime: str | None
    regime_history: tuple[RegimeObservation, ...]
    regime_map_note: str | None
    flow_windows: tuple
    opening_reserve_rao: int | None


@dataclass
class _History:
    pools: dict[int, SubnetPoolSnapshot]
    candles: dict[int, dict[datetime, MarketCandle]]
    flows: dict[tuple[int, str], dict[datetime, CapitalFlow]]
    quotes: dict[int, tuple[QuoteEstimate, ...]]
    regimes: dict[int, tuple[RegimeObservation, ...]]
    opening_reserve: dict[int, int | None]


class HistoryCache:
    """History this process has already read.

    The first decision for a lifecycle reads bars inside the retention window.
    A later decision reads only rows after that read. The returned view never
    includes a row after the decision. Quotes keep the latest block at or
    before the decision, which is the only block the evaluator reads.
    """

    def __init__(self) -> None:
        self.candles: dict[int, dict[datetime, MarketCandle]] = {}
        self.flows: dict[tuple[int, str], dict[datetime, CapitalFlow]] = {}
        self.quotes: dict[int, list[LiquidityEstimate]] = {}
        self.regimes: dict[int, list[MarketRegime]] = {}
        self.seen: set[int] = set()
        self.candle_through: dict[int, datetime] = {}
        self.flow_through: dict[int, datetime] = {}
        self.quote_through: dict[int, int] = {}
        self.regime_through: dict[int, int] = {}
        self.loaded_at: datetime | None = None
        self.passes = 0
        self.refresh_seconds = _positive_env("BTIS_STRATEGY_HISTORY_REFRESH_SECONDS", REFRESH_SECONDS)
        self.refresh_passes = _positive_env("BTIS_STRATEGY_HISTORY_REFRESH_PASSES", REFRESH_PASSES)
        self.retention = history_retention()

    def note_pass(self, now: datetime) -> bool:
        """Drop the cache when this process has been reading for 6 hours or N passes."""
        due = self.loaded_at is not None and (
            self.passes + 1 >= self.refresh_passes or now - self.loaded_at >= timedelta(seconds=self.refresh_seconds)
        )
        if due:
            self.clear()
        if self.loaded_at is None:
            self.loaded_at = now
        self.passes += 1
        return due

    def clear(self) -> None:
        self.candles.clear()
        self.flows.clear()
        self.quotes.clear()
        self.regimes.clear()
        self.seen.clear()
        self.candle_through.clear()
        self.flow_through.clear()
        self.quote_through.clear()
        self.regime_through.clear()
        self.loaded_at = None
        self.passes = 0

    def evict(self, block: Block) -> None:
        """Drop bars older than the strategy retention window."""
        span = self.retention
        cutoff = block.block_time - span
        block_cutoff = block.block_number - max(1, int(span.total_seconds() // BLOCK_SECONDS))
        for lifecycle_id, rows in list(self.candles.items()):
            kept = {start: row for start, row in rows.items() if start >= cutoff}
            if kept:
                self.candles[lifecycle_id] = kept
                visible = [start for start in kept if start <= block.block_time]
                self.candle_through[lifecycle_id] = max(visible or list(kept))
            else:
                self.candles.pop(lifecycle_id, None)
                self.candle_through.pop(lifecycle_id, None)
        for key, rows in list(self.flows.items()):
            kept = {start: row for start, row in rows.items() if start >= cutoff}
            if kept:
                self.flows[key] = kept
            else:
                self.flows.pop(key, None)
        for lifecycle_id, rows in list(self.regimes.items()):
            kept = [row for row in rows if row.as_of_block >= block_cutoff]
            if kept:
                self.regimes[lifecycle_id] = kept
                self.regime_through[lifecycle_id] = max(row.as_of_block for row in kept)
            else:
                self.regimes.pop(lifecycle_id, None)
                self.regime_through.pop(lifecycle_id, None)
        for lifecycle_id in list(self.flow_through):
            starts = [
                start
                for (life, _interval), rows in self.flows.items()
                if life == lifecycle_id
                for start in rows
                if start <= block.block_time
            ]
            if starts:
                self.flow_through[lifecycle_id] = max(starts)
            else:
                self.flow_through.pop(lifecycle_id, None)

    def keep(self, session: Session | None, row: object) -> None:
        if session is not None and row in session:
            session.expunge(row)

    def add_candle(self, session: Session | None, row: MarketCandle) -> None:
        self.candles.setdefault(row.lifecycle_id, {})[row.bucket_start] = row
        self.keep(session, row)

    def add_flow(self, session: Session | None, row: CapitalFlow) -> None:
        self.flows.setdefault((row.lifecycle_id, row.interval), {})[row.bucket_start] = row
        self.keep(session, row)

    def add_regime(self, session: Session | None, row: MarketRegime) -> None:
        if row.lifecycle_id is None:
            return
        key = (row.as_of_block, getattr(row, "model_version", None))
        kept = [
            item for item in self.regimes.get(row.lifecycle_id, [])
            if (item.as_of_block, getattr(item, "model_version", None)) != key
        ]
        kept.append(row)
        kept.sort(key=lambda item: item.as_of_block)
        self.regimes[row.lifecycle_id] = kept
        self.keep(session, row)

    def replace_quotes(self, session: Session | None, lifecycle_id: int, rows: list[LiquidityEstimate]) -> None:
        if not rows:
            return
        latest = max(row.block_number for row in rows)
        chosen = [row for row in rows if row.block_number == latest]
        previous = self.quote_through.get(lifecycle_id)
        if previous is not None and latest <= previous:
            return
        self.quotes[lifecycle_id] = chosen
        self.quote_through[lifecycle_id] = latest
        for row in chosen:
            self.keep(session, row)


def _load_history(
    session: Session,
    lifecycle_ids: list[int],
    block: Block,
    opening_cache: OpeningReserveCache | None = None,
    history_cache: HistoryCache | None = None,
    publisher=None,
) -> _History:
    if not lifecycle_ids:
        return _History({}, {}, {}, {}, {}, {})
    opening = opening_cache if opening_cache is not None else OpeningReserveCache()
    cache = history_cache if history_cache is not None else HistoryCache()
    cache.retention = history_retention(session, publisher)
    pools = {
        row.lifecycle_id: row
        for row in latest_snapshots(session, lifecycle_ids, block.block_number)
    }
    _read_candles(session, cache, lifecycle_ids, block)
    _read_flows(session, cache, lifecycle_ids, block)
    _read_quotes(session, cache, lifecycle_ids, block)
    _read_regimes(session, cache, lifecycle_ids, block)
    cache.evict(block)
    cache.seen.update(lifecycle_ids)
    candles, flows, quotes, regimes = _cached_view(cache, lifecycle_ids, block)
    reserves = {
        lifecycle_id: _rao(value)
        for lifecycle_id, (_origin, value) in opening.get(session, lifecycle_ids, block.block_number).items()
    }
    return _History(pools, candles, flows, quotes, regimes, reserves)


def _cached_view(cache: HistoryCache, lifecycle_ids: list[int], block: Block):
    """The same rows a full read would return, limited to this decision."""
    chosen = set(lifecycle_ids)
    candles = {
        lifecycle_id: {start: row for start, row in rows.items() if start <= block.block_time}
        for lifecycle_id, rows in cache.candles.items()
        if lifecycle_id in chosen
    }
    flows = {
        key: {start: row for start, row in rows.items() if start <= block.block_time}
        for key, rows in cache.flows.items()
        if key[0] in chosen
    }
    quotes = {}
    for lifecycle_id in lifecycle_ids:
        rows = cache.quotes.get(lifecycle_id, [])
        if rows and rows[0].block_number <= block.block_number:
            quotes[lifecycle_id] = _quotes(rows, block.block_number)
    regimes = {
        lifecycle_id: _regimes([row for row in rows if row.as_of_block <= block.block_number])
        for lifecycle_id, rows in cache.regimes.items()
        if lifecycle_id in chosen
    }
    return candles, flows, quotes, regimes


def _read_candles(session: Session, cache: HistoryCache, lifecycle_ids: list[int], block: Block) -> None:
    new_ids = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id not in cache.candle_through]
    old_ids = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id in cache.candle_through]
    if new_ids:
        for row in session.scalars(_candle_statement(new_ids, block, None, block.block_time - cache.retention)):
            cache.add_candle(session, row)
    if old_ids:
        after = min(cache.candle_through[lifecycle_id] for lifecycle_id in old_ids) - CANDLE_TRAIL
        for row in session.scalars(_candle_statement(old_ids, block, after)):
            cache.add_candle(session, row)
    for lifecycle_id in lifecycle_ids:
        starts = [start for start in cache.candles.get(lifecycle_id, {}) if start <= block.block_time]
        if starts:
            cache.candle_through[lifecycle_id] = max(starts)


def _candle_statement(lifecycle_ids: list[int], block: Block, after: datetime | None, not_before: datetime | None = None):
    statement = select(MarketCandle).where(
        MarketCandle.lifecycle_id.in_(lifecycle_ids),
        MarketCandle.interval == BAR_INTERVAL,
        MarketCandle.candle_basis == "spot_state",
        MarketCandle.bucket_start <= block.block_time,
    )
    if not_before is not None:
        statement = statement.where(MarketCandle.bucket_start >= not_before)
    if after is not None:
        statement = statement.where(MarketCandle.bucket_start > after)
    return statement


def _read_flows(session: Session, cache: HistoryCache, lifecycle_ids: list[int], block: Block) -> None:
    new_ids = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id not in cache.flow_through]
    old_ids = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id in cache.flow_through]
    if new_ids:
        for row in session.scalars(_flow_statement(new_ids, block, None, block.block_time - cache.retention)):
            cache.add_flow(session, row)
    if old_ids:
        after = min(cache.flow_through[lifecycle_id] for lifecycle_id in old_ids) - FLOW_TRAIL
        for row in session.scalars(_flow_statement(old_ids, block, after)):
            cache.add_flow(session, row)
    for lifecycle_id in lifecycle_ids:
        starts = [
            start for (life, _interval), rows in cache.flows.items() if life == lifecycle_id
            for start in rows if start <= block.block_time
        ]
        if starts:
            cache.flow_through[lifecycle_id] = max(starts)


def _flow_statement(lifecycle_ids: list[int], block: Block, after: datetime | None, not_before: datetime | None = None):
    statement = select(CapitalFlow).where(
        CapitalFlow.lifecycle_id.in_(lifecycle_ids),
        CapitalFlow.interval.in_((BAR_INTERVAL, *FLOW_WINDOWS)),
        CapitalFlow.bucket_start <= block.block_time,
    )
    if not_before is not None:
        statement = statement.where(CapitalFlow.bucket_start >= not_before)
    if after is not None:
        statement = statement.where(CapitalFlow.bucket_start > after)
    return statement


def _read_quotes(session: Session, cache: HistoryCache, lifecycle_ids: list[int], block: Block) -> None:
    fresh = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id not in cache.quote_through]
    rewind = [
        lifecycle_id for lifecycle_id in lifecycle_ids
        if lifecycle_id in cache.quote_through and cache.quote_through[lifecycle_id] > block.block_number
    ]
    for lifecycle_id in rewind:
        cache.quote_through.pop(lifecycle_id, None)
        cache.quotes.pop(lifecycle_id, None)
    if fresh or rewind:
        grouped: dict[int, list[LiquidityEstimate]] = {}
        for row in _latest_quote_rows(session, [*fresh, *rewind], block.block_number):
            grouped.setdefault(row.lifecycle_id, []).append(row)
        for lifecycle_id, rows in grouped.items():
            cache.replace_quotes(session, lifecycle_id, rows)
    held = [
        lifecycle_id for lifecycle_id in lifecycle_ids
        if lifecycle_id in cache.quote_through and cache.quote_through[lifecycle_id] <= block.block_number
    ]
    if not held:
        return
    floor = min(cache.quote_through[lifecycle_id] for lifecycle_id in held)
    grouped = {}
    for row in session.scalars(
        select(LiquidityEstimate).where(
            LiquidityEstimate.lifecycle_id.in_(held),
            LiquidityEstimate.block_number > floor,
            LiquidityEstimate.block_number <= block.block_number,
            LiquidityEstimate.direction.in_(("tao_to_alpha", "alpha_to_tao")),
        )
    ):
        grouped.setdefault(row.lifecycle_id, []).append(row)
    for lifecycle_id, rows in grouped.items():
        cache.replace_quotes(session, lifecycle_id, rows)


def _latest_quote_rows(session: Session, lifecycle_ids: list[int], block_number: int) -> list[LiquidityEstimate]:
    if not lifecycle_ids:
        return []
    latest = (
        select(
            LiquidityEstimate.lifecycle_id.label("lifecycle_id"),
            func.max(LiquidityEstimate.block_number).label("block_number"),
        )
        .where(
            LiquidityEstimate.lifecycle_id.in_(lifecycle_ids),
            LiquidityEstimate.block_number <= block_number,
            LiquidityEstimate.direction.in_(("tao_to_alpha", "alpha_to_tao")),
        )
        .group_by(LiquidityEstimate.lifecycle_id)
        .subquery()
    )
    return list(
        session.scalars(
            select(LiquidityEstimate).join(
                latest,
                (LiquidityEstimate.lifecycle_id == latest.c.lifecycle_id)
                & (LiquidityEstimate.block_number == latest.c.block_number),
            )
        )
    )


def _read_regimes(session: Session, cache: HistoryCache, lifecycle_ids: list[int], block: Block) -> None:
    new_ids = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id not in cache.regime_through]
    old_ids = [lifecycle_id for lifecycle_id in lifecycle_ids if lifecycle_id in cache.regime_through]
    if new_ids:
        floor = block.block_number - max(1, int(cache.retention.total_seconds() // BLOCK_SECONDS))
        for row in session.scalars(_regime_statement(new_ids, block, None, floor)):
            cache.add_regime(session, row)
    if old_ids:
        after = min(cache.regime_through[lifecycle_id] for lifecycle_id in old_ids) - 2
        for row in session.scalars(_regime_statement(old_ids, block, after)):
            cache.add_regime(session, row)
    for lifecycle_id in lifecycle_ids:
        blocks = [row.as_of_block for row in cache.regimes.get(lifecycle_id, []) if row.as_of_block <= block.block_number]
        if blocks:
            cache.regime_through[lifecycle_id] = max(blocks)


def _regime_statement(lifecycle_ids: list[int], block: Block, after: int | None, not_before: int | None = None):
    statement = (
        select(MarketRegime)
        .where(
            MarketRegime.scope == "subnet",
            MarketRegime.lifecycle_id.in_(lifecycle_ids),
            MarketRegime.as_of_block <= block.block_number,
        )
        .order_by(MarketRegime.as_of_block)
    )
    if not_before is not None:
        statement = statement.where(MarketRegime.as_of_block >= not_before)
    if after is not None:
        statement = statement.where(MarketRegime.as_of_block > after)
    return statement


def _subnet_frame(
    lifecycle_id: int,
    history: _History,
    block: Block,
    *,
    regime_map: dict | None,
    regime_map_enabled: bool,
    regime_uncertain_max_abs_t: Decimal,
    market_trades: tuple,
) -> _SubnetFrame:
    """Closes, volumes, candles, and regime labels for one subnet. Built once per bar."""
    starts = closed_starts(tuple(history.candles.get(lifecycle_id, {})), block.block_time)
    spot = history.candles.get(lifecycle_id, {})
    five = history.flows.get((lifecycle_id, BAR_INTERVAL), {})
    closes: list[int | None] = []
    volumes: list[int | None] = []
    candles: list[CandleBar] = []
    for start in starts:
        candle = spot.get(start)
        close = None if candle is None else _rao(candle.close_price_rao)
        volume = _flow_volume(five.get(start))
        closes.append(close)
        volumes.append(volume)
        candles.append(
            CandleBar(
                "spot_state",
                None if candle is None else _rao(candle.high_price_rao),
                None if candle is None else _rao(candle.low_price_rao),
                close,
                volume,
                block_number=block.block_number,
            )
        )
    last_flow = five.get(starts[-1]) if starts else None
    mapped_notes: list[str | None] = []
    observations_list: list[RegimeObservation] = []
    for item in history.regimes.get(lifecycle_id, ()):
        mapped, note = map_regime_observation(
            item.label,
            reason=item.evidence_reason,
            trend_t=item.trend_t,
            volatility=item.volatility_label,
            mapping=regime_map or {},
            enabled=regime_map_enabled,
            max_abs_t=regime_uncertain_max_abs_t,
        )
        mapped_notes.append(note)
        observations_list.append(
            RegimeObservation(
                block_number=item.block_number,
                label=mapped or item.label,
                confidence=item.confidence,
                quality=item.quality,
                evidence_reason=item.evidence_reason,
                trend_t=item.trend_t,
                volatility_label=item.volatility_label,
            )
        )
    observations = tuple(observations_list)
    opening = history.opening_reserve.get(lifecycle_id)
    return _SubnetFrame(
        starts,
        tuple(closes),
        tuple(volumes),
        tuple(candles),
        None if last_flow is None else _rao(last_flow.user_net_tao_rao),
        None if not observations else observations[-1].label,
        observations,
        None if not mapped_notes else mapped_notes[-1],
        _windows(history.flows, lifecycle_id, block.block_time, opening, market_trades, block.block_number),
        opening,
    )


def _rotation_universe(lifecycles, history: _History, block: Block, rotation: dict | None, frames: dict[int, _SubnetFrame]):
    """One rotation row per subnet. The closed-bar grid is the frame already built for that subnet."""
    return tuple(
        _rotation_row(
            item,
            history,
            block,
            None if rotation is None else rotation.get(item.id),
            frames[item.id].starts,
        )
        for item in lifecycles
    )


def _decision_context(
    lifecycle,
    block,
    pool,
    config_hash: str,
    history: _History,
    *,
    input_version: str = INPUT_VERSION,
    portfolio: PortfolioSnapshot | None = None,
    whale_rows: tuple = (),
    market_trades: tuple = (),
    fusion_rows: tuple = (),
    rotation: dict | None = None,
    universe: tuple = (),
    regime_map: dict | None = None,
    regime_map_enabled: bool = False,
    regime_uncertain_max_abs_t: Decimal = Decimal("2"),
    frame: _SubnetFrame | None = None,
    rotation_candidates: tuple | None = None,
) -> StrategyContext:
    base = pool_context(lifecycle, block, pool, config_hash)
    if frame is None:
        frame = _subnet_frame(
            lifecycle.id,
            history,
            block,
            regime_map=regime_map,
            regime_map_enabled=regime_map_enabled,
            regime_uncertain_max_abs_t=regime_uncertain_max_abs_t,
            market_trades=market_trades,
        )
    if rotation_candidates is None:
        rotation_candidates = tuple(
            _rotation_row(item, history, block, None if rotation is None else rotation.get(item.id))
            for item in universe
        )
    return replace(
        base,
        portfolio=portfolio or base.portfolio,
        quotes=history.quotes.get(lifecycle.id, ()),
        history_bars=len(frame.starts),
        closes_rao=frame.closes_rao,
        volumes_rao=frame.volumes_rao,
        net_flow_rao=frame.net_flow_rao,
        candles=frame.candles,
        opening_reserve_rao=frame.opening_reserve_rao,
        flow_windows=frame.flow_windows,
        regime=frame.regime,
        regime_history=frame.regime_history,
        regime_map_note=frame.regime_map_note,
        evaluation_interval=BAR_INTERVAL,
        input_version=input_version,
        whale_trades=whale_rows,
        fusion_factors=fusion_rows,
        rotation_candidates=rotation_candidates,
    )


def _with_technical(factors: tuple, value: Decimal | None) -> tuple:
    if value is None:
        return factors
    return tuple(FusionFactor(factor.name, value if factor.name == "technical" else factor.value) for factor in factors)


def _pairs(session: Session, publisher, block: int) -> tuple[tuple[int, int], ...]:
    configured = tuple((int(pair[0]), int(pair[1])) for pair in publisher.relative_pairs)
    if not publisher.derive_pairs:
        return configured
    extra = correlation_pairs(
        session,
        block,
        minimum=publisher.pair_min_correlation,
        min_observations=publisher.pair_min_observations,
        limit=publisher.max_derived_pairs,
    )
    seen = set(configured)
    return configured + tuple(pair for pair in extra if pair not in seen and (pair[1], pair[0]) not in seen)


def _relative_legs(history: _History, lifecycle_id: int, pairs: tuple[tuple[int, int], ...], block: Block, publisher, frames: dict[int, _SubnetFrame] | None = None):
    match = next((pair for pair in pairs if pair[0] == lifecycle_id), None)
    if match is None:
        return None
    left = _close_map(history, match[0], block, None if frames is None else frames.get(match[0]))
    right = _close_map(history, match[1], block, None if frames is None else frames.get(match[1]))
    series_a, series_b = shared_closes(left, right, as_of=block.block_time)
    train_a = split_prices(series_a, match[0], publisher.training_bars, publisher.eval_bars)
    train_b = split_prices(series_b, match[1], publisher.training_bars, publisher.eval_bars)
    if train_a is None or train_b is None:
        return None
    return train_a[0], train_b[0], train_a[1], train_b[1]


def _close_map(history: _History, lifecycle_id: int, block: Block, frame: _SubnetFrame | None = None) -> dict:
    if frame is not None:
        return {start: close for start, close in zip(frame.starts, frame.closes_rao)}
    spot = history.candles.get(lifecycle_id, {})
    starts = closed_starts(tuple(spot), block.block_time)
    return {start: None if spot.get(start) is None else _rao(spot[start].close_price_rao) for start in starts}


def _rotation_row(lifecycle, history: _History, block: Block, costs, starts: tuple | None = None) -> RotationCandidate:
    if starts is None:
        starts = closed_starts(tuple(history.candles.get(lifecycle.id, {})), block.block_time)
    five = history.flows.get((lifecycle.id, BAR_INTERVAL), {})
    last = five.get(starts[-1]) if starts else None
    net = None if last is None else _rao(last.user_net_tao_rao)
    return rotation_candidate(
        lifecycle.id,
        lifecycle.netuid,
        lifecycle.market_kind,
        lifecycle.ended_block,
        relative_strength=_close_return(history.candles.get(lifecycle.id, {}), starts),
        flow_ratio=flow_ratio(net, history.opening_reserve.get(lifecycle.id)),
        volume_rao=_flow_volume(five.get(starts[-1]) if starts else None),
        entry_cost_rao=None if costs is None else costs[0],
        exit_cost_rao=None if costs is None else costs[1],
        advantage_rao=None if costs is None else costs[2],
        risk_penalty=None if costs is None else costs[3],
    )


def _close_return(candles: dict, starts: tuple) -> Decimal | None:
    """Return of the last two stored closes. A missing close stays missing."""
    if len(starts) < 2:
        return None
    latest = candles.get(starts[-1])
    previous = candles.get(starts[-2])
    if latest is None or previous is None:
        return None
    last_close = _rao(latest.close_price_rao)
    prior_close = _rao(previous.close_price_rao)
    if last_close is None or prior_close in (None, 0):
        return None
    return (Decimal(last_close) - Decimal(prior_close)) / Decimal(prior_close)


def _windows(flows, lifecycle_id: int, as_of: datetime, opening: int | None, market_trades: tuple = (), block: int = 0) -> tuple[FlowWindow, ...]:
    windows: list[FlowWindow] = []
    for interval in FLOW_WINDOWS:
        rows = flows.get((lifecycle_id, interval), {})
        duration = timedelta(minutes=15) if interval == "15m" else timedelta(hours=1)
        closed = sorted(start for start in rows if start + duration <= as_of)
        if not closed:
            continue
        start = closed[-1]
        current = rows[start]
        previous = rows.get(start - duration)
        windows.append(
            FlowWindow(
                interval=interval,
                net_rao=_rao(current.user_net_tao_rao),
                opening_reserve_rao=opening,
                reserve_delta_rao=_rao(current.reserve_delta_tao_rao),
                previous_net_rao=None if previous is None else _rao(previous.user_net_tao_rao),
                trades=window_trades(
                    market_trades,
                    lifecycle_id=lifecycle_id,
                    block=block,
                    start=start,
                    end=window_end(start, interval),
                ),
            )
        )
    return tuple(windows)


def _quotes(rows: list[LiquidityEstimate], decision_block: int) -> tuple[QuoteEstimate, ...]:
    usable = [row for row in rows if row.block_number <= decision_block and row.direction in {"tao_to_alpha", "alpha_to_tao"}]
    if not usable:
        return ()
    latest = max(row.block_number for row in usable)
    quotes: list[QuoteEstimate] = []
    for row in usable:
        if row.block_number != latest:
            continue
        size = _rao(row.size_rao)
        if size is None:
            continue
        complete = row.output_rao is not None and row.price_impact is not None and not row.stale
        quotes.append(
            QuoteEstimate(
                lifecycle_id=row.lifecycle_id,
                block_number=row.block_number,
                direction=row.direction,  # type: ignore[arg-type]
                size_rao=size,
                output_rao=_rao(row.output_rao),
                fee_rao=_rao(row.fee_rao),
                slippage_rao=_rao(row.slippage_rao),
                price_impact=row.price_impact,
                model_version=row.model_version,
                quoted_at=row.quoted_at,
                quality="complete" if complete else "withheld" if row.stale else "incomplete",
            )
        )
    return tuple(quotes)


def _regimes(rows: list[MarketRegime]) -> tuple[RegimeObservation, ...]:
    return tuple(
        RegimeObservation(
            block_number=row.as_of_block,
            label=row.label,
            confidence=row.confidence,
            quality="complete",
            evidence_reason=_evidence_reason(row.evidence),
            trend_t=_evidence_t(row.evidence),
            volatility_label=row.volatility_label,
        )
        for row in rows
    )


def _evidence_reason(evidence: dict | None) -> str | None:
    if not evidence:
        return None
    reason = evidence.get("reason")
    return reason if isinstance(reason, str) and reason else None


def _evidence_t(evidence: dict | None) -> Decimal | None:
    if not evidence:
        return None
    raw = evidence.get("t")
    if raw is None or raw == "":
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        return None


def _flow_volume(row: CapitalFlow | None) -> int | None:
    if row is None or row.user_buy_tao_rao is None or row.user_sell_tao_rao is None:
        return None
    buy = _rao(row.user_buy_tao_rao)
    sell = _rao(row.user_sell_tao_rao)
    if buy is None or sell is None:
        return None
    return buy + sell


def _rao(value: Decimal | None) -> int | None:
    """An integer rao amount. A fractional value stays missing rather than rounded."""
    if value is None:
        return None
    integral = value.to_integral_value()
    if integral != value:
        return None
    return int(integral)


def pool_context(lifecycle: SubnetLifecycle, block: Block, pool: SubnetPoolSnapshot, config_hash: str) -> StrategyContext:
    spot = None if pool.spot_price_rao is None else int(pool.spot_price_rao)
    quality = "complete" if spot is not None and pool.fee_rate is not None else "incomplete"
    identity = SubnetIdentity(
        lifecycle_id=lifecycle.id,
        netuid=lifecycle.netuid,
        mechanism=lifecycle.mechanism,
        market_kind=lifecycle.market_kind,
        registered_at_block=lifecycle.registered_at_block,
        ended_block=lifecycle.ended_block,
        network="finney",
        spec_version=block.spec_version or 0,
        block_number=block.block_number,
        block_hash=block.block_hash,
        event_time=block.block_time,
        available_at=None,
        observed_at=block.block_time,
        quality=quality,
    )
    market = MarketSnapshot(
        lifecycle_id=lifecycle.id,
        block_number=block.block_number,
        block_hash=block.block_hash,
        event_time=block.block_time,
        available_at=None,
        observed_at=block.block_time,
        source_id=f"pool:{block.block_number}",
        tao_reserve_rao=None if pool.tao_reserve_rao is None else int(pool.tao_reserve_rao),
        alpha_reserve_rao=None if pool.alpha_reserve_rao is None else int(pool.alpha_reserve_rao),
        spot_price_rao=spot,
        fee_rate=pool.fee_rate,
        quality=quality,
    )
    return StrategyContext(
        identity=identity,
        market=market,
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=block.block_number,
        as_of=block.block_time,
        config_hash=config_hash,
        input_version=INPUT_VERSION,
        history_bars=0,
    )


def _store_signal(session, name, version, config_hash, signal, context, moment, version_id: int | None = None) -> bool:
    if session.get(StrategySignal, signal.signal_id) is not None:
        return False
    row = session.get(Strategy, name)
    if row is None:
        row = Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED")
        session.add(row)
        session.flush()
    if version_id is not None:
        version_row = session.get(StrategyVersion, version_id)
        if version_row is None or version_row.strategy_id != name or version_row.config_hash != config_hash:
            return False
    else:
        version_row = session.scalars(
            select(StrategyVersion).where(StrategyVersion.strategy_id == name, StrategyVersion.version == version)
        ).first()
        if version_row is None:
            version_row = StrategyVersion(
                strategy_id=name,
                version=version,
                code_hash=version,
                config_hash=config_hash,
                created_at=moment,
            )
            session.add(version_row)
            session.flush()
        elif version_row.config_hash != config_hash:
            return False
    run = StrategyRun(version_id=version_row.id, evaluated_at=moment, watermark_block=context.as_of_block, status="completed")
    session.add(run)
    session.flush()
    decision = signal.decision
    session.add(
        StrategySignal(
            signal_id=signal.signal_id,
            run_id=run.id,
            version_id=version_row.id,
            lifecycle_id=context.identity.lifecycle_id,
            netuid=context.identity.netuid,
            action=decision.action,
            signal_score=None,
            score_is_probability=False,
            as_of_block=context.as_of_block,
            as_of=context.as_of,
            reference_price_rao=None if context.market.spot_price_rao is None else Decimal(context.market.spot_price_rao),
            entry_quote_rao=None,
            data_quality=context.market.quality,
            validation_status="UNVALIDATED",
            execution_enabled=False,
            reasons=list(decision.reasons),
            input_version=context.input_version,
            target_strategy=context.target_strategy,
            regime_map_note=context.regime_map_note,
        )
    )
    session.flush()
    for factor in decision.factors:
        session.add(
            SignalFactor(
                signal_id=signal.signal_id,
                name=factor.name,
                value=factor.value,
                weight=factor.weight,
                contribution=factor.contribution,
                source_id=factor.source_id,
            )
        )
    session.add(SignalHistory(signal_id=signal.signal_id, state="CREATED", reason=decision.reasons[0], effective_at=moment))
    return True


@dataclass(frozen=True)
class ResearchRun:
    stored: int
    rejected: int
    status: str
    reasons: tuple[str, ...]


def evaluate_saved(
    session: Session,
    version_id: int,
    start: int,
    end: int,
    moment: datetime,
    *,
    max_price_impact: Decimal | None = None,
) -> ResearchRun:
    """Evaluate one pinned configuration. A gap stores nothing. The strategy checkpoint is not moved."""
    stored_version = load_version(session, version_id)
    if stored_version is None:
        raise ConfigError("version")
    if end < start:
        raise ConfigError("range")
    before = session.get(StrategyCheckpoint, CONSUMER)
    before_block = None if before is None else before.watermark_block
    present = session.scalar(
        select(func.count()).select_from(Block).where(Block.block_number >= start, Block.block_number <= end)
    )
    if int(present or 0) != end - start + 1:
        _guard_checkpoint(session, before_block)
        return ResearchRun(0, 0, "gap", ("gap",))
    lifecycles = [
        lifecycle
        for lifecycle in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.market_kind == "alpha_amm"))
        if lifecycle.ended_block is None and lifecycle.mechanism is not None
    ]
    registry = research_registry()
    stored = 0
    rejected = 0
    opening_cache = OpeningReserveCache()
    history = HistoryCache()
    publisher = _publisher_settings()
    for number in range(start, end + 1):
        block = session.get(Block, number)
        if block is None:
            _guard_checkpoint(session, before_block)
            return ResearchRun(stored, rejected, "gap", ("gap",))
        stored_here, rejected_here = _evaluate_block(
            session,
            registry,
            lifecycles,
            block,
            moment,
            only=stored_version.normalized.name,
            input_version="btss-research-v1",
            pinned_version_id=version_id,
            max_price_impact=max_price_impact,
            opening_cache=opening_cache,
            history_cache=history,
            publisher=publisher,
        )
        stored += stored_here
        rejected += rejected_here
    _guard_checkpoint(session, before_block)
    status = "evaluated" if stored else "no_signal"
    return ResearchRun(stored, rejected, status, ())


def _written_version(session: Session, name: str, version: str, version_id: int | None) -> StrategyVersion | None:
    """The row `_store_signal` will attach, without creating one.

    A selected or pinned id is that row. With no selection the publisher writes
    strategy name plus version "0". A missing row is left for `_store_signal` to create.
    """
    if version_id is not None:
        row = session.get(StrategyVersion, version_id)
        if row is None or row.strategy_id != name:
            return None
        return row
    return session.scalars(
        select(StrategyVersion).where(StrategyVersion.strategy_id == name, StrategyVersion.version == version)
    ).first()


def _entry_allowed(session: Session, name: str, version: str, version_id: int | None, action: str) -> bool:
    """A version whose latest review is not APPROVED does not open positions.

    REVOKED is one such review. Any other non-APPROVED status is dropped the
    same way. An exit still publishes. The check uses the version row this
    publish writes, not the absence of a selection. A missing row, or a row
    with no review, does not block a BUY.
    """
    from app.strategy.validation import latest_review

    if action != "BUY":
        return True
    row = _written_version(session, name, version, version_id)
    if row is None:
        return True
    review = latest_review(session, row.id)
    if review is None:
        return True
    return review.status == "APPROVED"


def _challengers(session: Session, name: str, selected_id: int | None, limit: int) -> list[tuple[dict[str, object], int]]:
    """Approved child versions other than the selected one, newest first, capped."""
    if limit < 1:
        return []
    rows = session.scalars(
        select(StrategyVersion)
        .where(
            StrategyVersion.strategy_id == name,
            StrategyVersion.parent_version_id.is_not(None),
            StrategyVersion.id.in_(approved_version_ids()),
        )
        .order_by(StrategyVersion.id.desc())
    ).all()
    found: list[tuple[dict[str, object], int]] = []
    for row in rows:
        if selected_id is not None and row.id == selected_id:
            continue
        stored = load_version(session, row.id)
        if stored is None:
            continue
        found.append((dict(stored.normalized.parameters), stored.version_id))
        if len(found) >= limit:
            break
    return found


def _resolved(session: Session, name: str, pinned_version_id: int | None) -> tuple[dict[str, object], int | None] | None:
    if pinned_version_id is not None:
        stored = load_version(session, pinned_version_id)
        if stored is None or stored.normalized.name != name:
            return None
        return dict(stored.normalized.parameters), stored.version_id
    selected = selected_configuration(session, name)
    if selected is None:
        return {}, None
    return dict(selected.normalized.parameters), selected.version_id


def _liquidity_requested(session: Session, pinned_version_id: int | None) -> bool:
    if pinned_version_id is not None:
        stored = load_version(session, pinned_version_id)
        return stored is not None and stored.normalized.name == "liquidity"
    return selected_configuration(session, "liquidity") is not None


def _evaluate_strategy(registry: Registry, strategy, parameters: dict[str, object], context: StrategyContext):
    if strategy.name in registry._entries:
        return registry.evaluate_one(strategy.name, parameters, context)
    local = Registry()
    local.register(strategy, "RESEARCH")
    return local.evaluate_one(strategy.name, parameters, context)


def _guard_checkpoint(session: Session, watermark: int | None) -> None:
    current = session.get(StrategyCheckpoint, CONSUMER)
    observed = None if current is None else current.watermark_block
    if observed != watermark:
        raise RuntimeError("research evaluation moved the strategy checkpoint")
