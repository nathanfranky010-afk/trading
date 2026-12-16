"""Ordered BTAS pass over stored blocks. A module writes its checkpoint only after its rows are stored."""

from __future__ import annotations

import contextvars
import logging
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable, Iterator

from sqlalchemy import func, inspect as sa_inspect, or_, select, text
from sqlalchemy.orm import Session

from app.analytics import derived
from app.analytics.market import WINDOW_SECONDS
from app.blockchain.acceptance import accepted_spec_versions
from app.collectors.continuity import Segment
from app.config.settings import Settings
from app.database.models import (
    Block,
    BlockchainEvent,
    CapitalFlow,
    CollectionCheckpoint,
    DataQualityIssue,
    MarketCandle,
    MarketTransaction,
    SubnetLifecycle,
    SubnetPoolSnapshot,
    SystemHealth,
)
from app.database.partitions import ensure_upcoming_partitions
from app.processing.anomalies import percent_change, record_return
from app.processing.apply import apply_candles, apply_stake_event
from app.processing.candles import bucket_start
from app.processing.flows import flow_formula
from app.processing.flows import FlowInput, build_flows, store_flows
from app.processing.trades import FEE_RATE, ClassifiedTrade, execution_price_rao
from app.workers.catchup import (
    CatchupPolicy,
    analytics_resume_block,
    parse_held_head,
    policy_from_env,
    skip_note,
    stored_block_at_or_before,
)
from app.processing.wallets import (
    buy_hits,
    parse_transfer,
    record_whale,
    sell_hits,
    stake_move_hits,
    transfer_hits,
)

INGESTION = "live_blocks"
TRADES = "analytics_trades"
CANDLES = "analytics_candles"
FLOWS = "analytics_flows"
WHALES = "analytics_whales"
ANOMALIES = "analytics_anomalies"
REGIMES = "analytics_regimes"
CORRELATIONS = "analytics_correlations"
SCORES = "analytics_scores"
INDICATORS = "analytics_indicators"
HEALTH_PREFIX = "btas:"
STAKE_EVENTS = ("StakeAdded", "StakeRemoved")

PROCESSED = "processed"
UP_TO_DATE = "up_to_date"
INSUFFICIENT = "insufficient_history"
UNSUPPORTED = "unsupported_runtime"
FAILED = "processing_failed"
STATUSES = frozenset({INSUFFICIENT, UNSUPPORTED, FAILED})


@dataclass(frozen=True)
class ModuleResult:
    stream: str
    status: str
    last_block: int | None
    rows: int
    detail: str | None = None
    seconds: float = 0.0


@dataclass(frozen=True)
class BlockFact:
    number: int
    time: datetime
    spec: int | None


@dataclass(frozen=True)
class PoolRollup:
    rows: int
    priced: int
    low_spot: int | None
    high_spot: int | None
    open_spot: int | None
    close_spot: int | None
    first_tao: int | None
    last_tao: int | None
    tao_in: int | None
    alpha_in: int | None
    alpha_out: int | None


@dataclass(frozen=True)
class Outcome:
    status: str
    rows: int
    detail: str | None = None


Step = Callable[[Session, Settings, int, int, int | None, datetime], Outcome]
_POLICY: contextvars.ContextVar[CatchupPolicy | None] = contextvars.ContextVar("btis_analytics_catchup", default=None)


def run_pipeline(
    session: Session,
    settings: Settings,
    *,
    now: datetime | None = None,
    catchup: CatchupPolicy | None = None,
) -> list[ModuleResult]:
    """Trades, then candles, flows, and whales, then anomalies. No ingestion checkpoint means no work."""
    moment = now or datetime.now(timezone.utc)
    token = _POLICY.set(catchup if catchup is not None else policy_from_env("ANALYTICS"))
    try:
        return _run_pipeline(session, settings, moment)
    finally:
        _POLICY.reset(token)


def _run_pipeline(session: Session, settings: Settings, moment: datetime) -> list[ModuleResult]:
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    if ingestion is None or ingestion.last_block is None:
        return []
    target = ingestion.last_block
    # Pin the height. A later read can see the collector move live_blocks; that is not an analytics write.
    marker = (ingestion.last_block, ingestion.last_hash)
    from app.collectors.segments import segment_at

    segment, _found = segment_at(session, target)
    if segment is None:
        detail = f"block {target} is not in a contiguous stored segment"
        _health(session, TRADES, INSUFFICIENT, None, detail, moment)
        return [ModuleResult(TRADES, INSUFFICIENT, None, 0, detail)]
    modules: list[tuple[str, tuple[str, ...], Step]] = [
        (TRADES, (), _trades),
        (CANDLES, (TRADES,), _candles),
        (FLOWS, (TRADES,), _flows),
        (WHALES, (TRADES,), _whales),
        (ANOMALIES, (CANDLES,), _anomalies),
    ]
    if settings.btas.regime is not None:
        modules.append((REGIMES, (CANDLES,), _regimes))
    if settings.btas.correlation is not None:
        modules.append((CORRELATIONS, (CANDLES,), _correlations))
    if settings.btas.scoring is not None:
        modules.append((SCORES, (REGIMES, FLOWS, WHALES, CANDLES), _scores))
    if settings.btas.indicators is not None:
        modules.append((INDICATORS, (CANDLES,), _indicators))
    results: dict[str, ModuleResult] = {}
    for stream, upstreams, step in modules:
        lasts = [_last(session, upstream) for upstream in upstreams]
        missing = next((upstream for upstream, last in zip(upstreams, lasts) if last is None), None)
        limit = target if not upstreams else (None if missing else min(lasts))
        if limit is None:
            prior = results.get(missing)
            status = prior.status if prior is not None and prior.status in STATUSES else INSUFFICIENT
            detail = f"{missing} has no checkpoint" + ("" if prior is None or prior.detail is None else f": {prior.detail}")
            _health(session, stream, status, None, detail, moment)
            results[stream] = ModuleResult(stream, status, None, 0, detail)
            continue
        started = time.perf_counter()
        result = _run(session, settings, stream, segment, limit, step, moment, marker)
        results[stream] = replace(result, seconds=time.perf_counter() - started)
    if _wrote_ingestion(session, marker):
        raise RuntimeError("analytics pipeline changed the ingestion checkpoint")
    return list(results.values())


def latest_status(session: Session, stream: str) -> tuple[str, str | None] | None:
    """Most recent recorded state for a stream, or None when no pass has run for it."""
    row = session.scalars(
        select(SystemHealth)
        .where(SystemHealth.process == HEALTH_PREFIX + stream)
        .order_by(SystemHealth.sampled_at.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    if row.last_error is None or row.last_error.startswith("skipped:"):
        return PROCESSED, row.last_error
    code, _, detail = row.last_error.partition(": ")
    return code, detail or None


def _resume(
    session: Session,
    stream: str,
    previous: int | None,
    segment_first: int,
    limit: int,
    policy: CatchupPolicy,
) -> tuple[int, int | None]:
    start, resume = analytics_resume_block(
        previous,
        segment_first,
        limit,
        policy,
        held_head=parse_held_head(_stream_note(session, stream)),
    )
    if resume is None:
        return start, None
    snapped = stored_block_at_or_before(session, resume)
    if snapped is None or previous is None or snapped <= previous:
        walked = segment_first if previous is None or previous < segment_first else previous + 1
        return walked, None
    return snapped + 1, snapped


def _stream_note(session: Session, stream: str) -> str | None:
    return session.scalars(
        select(SystemHealth.last_error)
        .where(SystemHealth.process == HEALTH_PREFIX + stream)
        .order_by(SystemHealth.sampled_at.desc())
        .limit(1)
    ).first()


def _run(
    session: Session,
    settings: Settings,
    stream: str,
    segment: Segment,
    limit: int,
    step: Step,
    moment: datetime,
    marker: tuple[int | None, str | None] | None = None,
) -> ModuleResult:
    previous = _last(session, stream)
    limit = min(limit, segment.last)
    if previous is not None and previous >= limit:
        return ModuleResult(stream, UP_TO_DATE, previous, 0)
    policy = _POLICY.get()
    if policy is None:
        policy = policy_from_env("ANALYTICS")
    start, resume = _resume(session, stream, previous, segment.first, limit, policy)
    previous_for_step = previous if resume is None else resume
    note = None
    if resume is not None and previous is not None and resume > previous:
        count = resume - previous
        note = skip_note(count, previous + 1, resume, limit)
        logging.getLogger("btis.workers").info(
            "skipped %s blocks %s through %s on %s; resume %s; lookback %s; head %s",
            count,
            previous + 1,
            resume,
            stream,
            resume,
            policy.warmup,
            limit,
        )
    if start > limit:
        return ModuleResult(stream, UP_TO_DATE, previous, 0)
    _bind_unseen_specs(session, start, limit)
    allowed = accepted_spec_versions(session)
    blocked = session.scalars(
        select(Block)
        .where(
            Block.block_number.between(start, limit),
            or_(Block.spec_version.is_(None), Block.spec_version.not_in(allowed)),
        )
        .order_by(Block.block_number)
        .limit(1)
    ).first()
    end = limit if blocked is None else blocked.block_number - 1
    unsupported = None if blocked is None else f"block {blocked.block_number} spec {blocked.spec_version} is not in {list(allowed)}"
    if end < start:
        _health(session, stream, UNSUPPORTED, previous, unsupported, moment)
        return _done(session, ModuleResult(stream, UNSUPPORTED, previous, 0, unsupported), marker)
    try:
        with session.begin_nested():
            outcome = step(session, settings, start, end, previous_for_step, moment)
            if outcome.status == PROCESSED:
                _advance(session, stream, end, moment)
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"[:500]
        _health(session, stream, FAILED, previous, detail, moment)
        return _done(session, ModuleResult(stream, FAILED, previous, 0, detail), marker)
    if outcome.status != PROCESSED:
        _health(session, stream, outcome.status, previous, outcome.detail, moment)
        return _done(session, ModuleResult(stream, outcome.status, previous, outcome.rows, outcome.detail), marker)
    if unsupported is not None:
        _health(session, stream, UNSUPPORTED, end, unsupported, moment)
        return _done(session, ModuleResult(stream, UNSUPPORTED, end, outcome.rows, unsupported), marker)
    _health(session, stream, PROCESSED, end, note, moment)
    return _done(session, ModuleResult(stream, PROCESSED, end, outcome.rows, note), marker)


def _bind_unseen_specs(session: Session, start: int, end: int) -> None:
    """Bind a stored COMPATIBLE decoder when this window contains a spec this process has not loaded."""
    from app.blockchain.adaptation import load_compatible
    from app.blockchain.runtimes import EXTRA, PROFILES

    specs = session.execute(select(Block.spec_version).where(Block.block_number.between(start, end))).yield_per(4000)
    if any(spec is not None and spec not in PROFILES and spec not in EXTRA for (spec,) in specs):
        load_compatible(session)


def _trades(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    stored = 0
    for event in _iter_events(session, start, end):
        if event.module != "SubtensorModule" or event.event_name not in STAKE_EVENTS:
            continue
        existing = session.get(MarketTransaction, (event.block_number, event.event_index))
        if existing is not None:
            session.expunge(existing)
            continue
        attributes = event.attributes
        if not isinstance(attributes, list) or len(attributes) < 6:
            _issue(session, event, "attribute_shape", "stake event is not a six-field tuple")
            continue
        lifecycle = _lifecycle_at(session, int(attributes[4]), event.block_number)
        if lifecycle is None:
            _issue(session, event, "no_lifecycle", f"netuid {attributes[4]} has no open lifecycle at the block")
            continue
        pool = session.get(SubnetPoolSnapshot, (event.block_number, lifecycle.id))
        fee_rate = None if pool is None else pool.fee_rate
        spot = None if pool is None or pool.spot_price_rao is None else int(pool.spot_price_rao)
        if pool is not None:
            session.expunge(pool)
        if lifecycle.market_kind == "alpha_amm" and fee_rate is None:
            _issue(session, event, "missing_fee", "Swap.FeeRate was not observed at the block")
            continue
        trade = apply_stake_event(
            session,
            block_number=event.block_number,
            event_index=event.event_index,
            lifecycle_id=lifecycle.id,
            event_name=event.event_name,
            attributes=attributes,
            market_kind=lifecycle.market_kind,
            companion_events=_companion_names(session, event.block_number, event.extrinsic_index),
            spot_price_rao=spot,
            # Root rows do not read the fee rate.
            fee_rate=FEE_RATE if fee_rate is None else fee_rate,
            spec_version=_spec_at(session, event.block_number),
        )
        if trade is not None:
            stored += 1
    return Outcome(PROCESSED, stored)


def _candles(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    stored = 0
    closed = 0
    for interval in _intervals(settings):
        for bucket, inside in _closed_buckets(session, interval, end, previous):
            closed += 1
            pools = _pools(session, inside)
            trades = _stored_trades(session, inside[0].number, inside[-1].number)
            _partition(session, end, bucket)
            for lifecycle in _covered_lifecycles(session, inside):
                key = ("spot_state", interval, bucket, lifecycle.id)
                if session.get(MarketCandle, key) is not None:
                    continue
                rollup = pools.get(lifecycle.id)
                if rollup is None or rollup.rows != len(inside) or rollup.priced != rollup.rows:
                    prices = []
                else:
                    prices = [rollup.open_spot, rollup.high_spot, rollup.low_spot, rollup.close_spot]
                executed = [trade for trade in trades.get(lifecycle.id, []) if trade.tx_type in {"alpha_buy", "alpha_sell"}]
                apply_candles(
                    session,
                    lifecycle_id=lifecycle.id,
                    when=bucket,
                    interval=interval,
                    spot_prices=prices,
                    trades=executed,
                )
                stored += 2
    if closed == 0 and previous is None:
        return Outcome(INSUFFICIENT, 0, "no closed bucket is fully covered by stored blocks")
    return Outcome(PROCESSED, stored)


def _flows(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    stored = 0
    closed = 0
    for interval in _intervals(settings):
        for bucket, inside in _closed_buckets(session, interval, end, previous):
            pools = _pools(session, inside)
            trades = _stored_trades(session, inside[0].number, inside[-1].number)
            unscanned = _unclassified(session, inside[0].number, inside[-1].number)
            lifecycles = _alpha_lifecycles(session, inside)
            universe = {lifecycle.id for lifecycle in lifecycles}
            inputs = []
            for lifecycle in lifecycles:
                rollup = pools.get(lifecycle.id)
                complete = rollup is not None and rollup.rows == len(inside)
                rows = trades.get(lifecycle.id, [])
                inputs.append(
                    FlowInput(
                        lifecycle_id=lifecycle.id,
                        scanned=lifecycle.first_seen_block <= inside[0].number and lifecycle.id not in unscanned,
                        buys=[trade for trade in rows if trade.tx_type == "alpha_buy"],
                        sells=[trade for trade in rows if trade.tx_type == "alpha_sell"],
                        transfer_tao_equivalent_rao=sum(trade.tao_rao for trade in rows if trade.tx_type == "stake_transfer"),
                        reserve_first_rao=None if not complete else rollup.first_tao,
                        reserve_last_rao=None if not complete else rollup.last_tao,
                        emission_tao_in_rao=None if not complete else rollup.tao_in,
                        emission_alpha_in_rao=None if not complete else rollup.alpha_in,
                        emission_alpha_out_rao=None if not complete else rollup.alpha_out,
                    )
                )
            closed += 1
            version = flow_formula(inside[-1].spec)
            fresh = [
                replace(row, formula_version=version)
                for row in build_flows(inputs, universe=universe, when=bucket, interval=interval)
                if session.get(CapitalFlow, (row.lifecycle_id, row.interval, row.bucket_start)) is None
            ]
            withheld = [
                CapitalFlow(lifecycle_id=item.lifecycle_id, interval=interval, bucket_start=bucket, formula_version=version)
                for item in inputs
                if not item.scanned and session.get(CapitalFlow, (item.lifecycle_id, interval, bucket)) is None
            ]
            if fresh or withheld:
                _partition(session, end, bucket)
                store_flows(session, fresh)
                session.add_all(withheld)
                session.flush()
                stored += len(fresh) + len(withheld)
    if closed == 0 and previous is None:
        return Outcome(INSUFFICIENT, 0, "no closed bucket is fully covered by stored blocks")
    return Outcome(PROCESSED, stored)


def rescan_whale_thresholds(session: Session, settings: Settings) -> int:
    """Store percentile and price-impact hits for trades already classified. Existing rows stay."""
    first = session.scalar(select(func.min(MarketTransaction.block_number)))
    last = session.scalar(select(func.max(MarketTransaction.block_number)))
    if first is None or last is None:
        return 0
    return _whales(session, settings, int(first), int(last), None, datetime.now(timezone.utc)).rows


def _whales(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    times: dict[int, datetime] = {}
    stored = 0
    prior_sizes: dict[int, list[int]] = {}
    for row in session.scalars(
        select(MarketTransaction)
        .where(MarketTransaction.block_number.between(start, end))
        .order_by(MarketTransaction.block_number, MarketTransaction.event_index)
    ).yield_per(1000):
        trade = _trade(row)
        pool = session.get(SubnetPoolSnapshot, (row.block_number, row.lifecycle_id))
        reserve = None if pool is None else _int(pool.tao_reserve_rao)
        if pool is not None:
            session.expunge(pool)
        session.expunge(row)
        history = prior_sizes.get(row.lifecycle_id, [])
        hits = buy_hits(
            trade,
            settings.whales,
            reserve_tao_rao=reserve,
            history_tao_rao=history,
            price_impact=row.price_impact,
        ) + sell_hits(
            trade,
            settings.whales,
            reserve_tao_rao=reserve,
            history_tao_rao=history,
            price_impact=row.price_impact,
        )
        if trade.tx_type in {"alpha_buy", "alpha_sell"} and trade.tao_rao is not None:
            prior_sizes.setdefault(row.lifecycle_id, []).append(trade.tao_rao)
        for hit in hits:
            stored += record_whale(
                session,
                hit,
                block_number=row.block_number,
                event_index=row.event_index,
                event_time=_block_time(session, times, row.block_number),
                lifecycle_id=row.lifecycle_id,
            )
    for event in _iter_events(session, start, end):
        if event.module == "Balances" and event.event_name == "Transfer" and isinstance(event.attributes, dict):
            hits = transfer_hits(parse_transfer(event.attributes), settings.whales)
            lifecycle_id = None
        elif event.event_name == "StakeAndHotkeyTransferred" and isinstance(event.attributes, dict):
            hits = stake_move_hits(event.attributes, settings.whales)
            lifecycle = _lifecycle_at(session, int(event.attributes["origin_netuid"]), event.block_number)
            lifecycle_id = None if lifecycle is None else lifecycle.id
        else:
            continue
        for hit in hits:
            stored += record_whale(
                session,
                hit,
                block_number=event.block_number,
                event_index=event.event_index,
                event_time=_block_time(session, times, event.block_number),
                lifecycle_id=lifecycle_id,
            )
    return Outcome(PROCESSED, stored)


def _indicators(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    spec = settings.btas.indicators
    if spec is None:
        return Outcome(PROCESSED, 0)
    return Outcome(PROCESSED, derived.indicators(session, spec, end, previous).rows)


def _anomalies(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    anomaly = settings.anomalies
    width = timedelta(seconds=WINDOW_SECONDS["5m"])
    evaluated_until = None if previous is None else session.get(Block, previous).block_time
    longest = 0
    evaluated = 0
    for lifecycle in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.market_kind == "alpha_amm")):
        candles = _anomaly_candles(session, lifecycle.id, evaluated_until, width, anomaly.min_points)
        returns: list[tuple[datetime, Decimal | None]] = []
        for before, after in zip(candles, candles[1:]):
            adjacent = after.bucket_start - before.bucket_start == width
            value = percent_change(after.close_price_rao, before.close_price_rao) if adjacent else None
            returns.append((after.bucket_start, value))
        longest = max(longest, len(returns))
        for index in range(anomaly.min_points, len(returns)):
            bucket = returns[index][0]
            if evaluated_until is not None and bucket + width <= evaluated_until:
                continue
            window = [value for _, value in returns[index - anomaly.min_points : index + 1]]
            record_return(
                session,
                lifecycle_id=lifecycle.id,
                bucket_start=bucket,
                values=window,
                settings=anomaly,
                opened_at=moment,
            )
            evaluated += 1
    needed = anomaly.min_points + 1
    if longest < needed and previous is None:
        return Outcome(INSUFFICIENT, 0, f"needs {needed} consecutive 5m returns ({anomaly.min_points} prior plus the scored one); longest series has {longest}")
    return Outcome(PROCESSED, evaluated)


def _regimes(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    regime = settings.btas.regime
    closed = _closed_five_minute(session, end, previous)
    result = derived.regimes(session, regime, derived.aligned_points(closed, regime.every_buckets))
    if result.evaluated == 0 and previous is None:
        return Outcome(INSUFFICIENT, 0, _short(session, end, regime.lookback_buckets, regime.lookback))
    return Outcome(PROCESSED, result.rows)


def _correlations(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    correlation = settings.btas.correlation
    closed = _closed_five_minute(session, end, previous)
    points = {window: derived.aligned_points(closed, every) for window, every in correlation.every_buckets.items()}
    result = derived.correlations(session, correlation, points)
    if result.evaluated == 0 and previous is None:
        shortest = min(correlation.windows, key=lambda window: WINDOW_SECONDS[window])
        return Outcome(INSUFFICIENT, 0, _short(session, end, WINDOW_SECONDS[shortest] // WINDOW_SECONDS["5m"], shortest))
    return Outcome(PROCESSED, result.rows)


def _scores(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    scoring = settings.btas.scoring
    closed = _closed_five_minute(session, end, previous)
    result = derived.scores(session, scoring, settings.btas.score_weights_pct, derived.aligned_points(closed, scoring.every_buckets))
    if result.evaluated == 0 and previous is None:
        return Outcome(INSUFFICIENT, 0, _short(session, end, scoring.lookback_buckets, scoring.lookback))
    return Outcome(PROCESSED, result.rows)


def select_anomaly_starts(
    starts: list[datetime],
    evaluated_until: datetime | None,
    width: timedelta,
    min_points: int,
) -> list[datetime]:
    """Keep a suffix that scores the same new buckets as the full history.

    A time window drops the lookback when a gap pushes the last `min_points + 1`
    candles further back than the clock. Those candles are always kept, plus every
    candle that can still produce an unscored return.
    """
    ordered = list(starts)
    if evaluated_until is None or not ordered:
        return ordered
    frontier = evaluated_until - width
    prior = [start for start in ordered if start <= frontier]
    recent = [start for start in ordered if start > frontier]
    return prior[-(int(min_points) + 1) :] + recent


def _anomaly_candles(session: Session, lifecycle_id: int, evaluated_until: datetime | None, width: timedelta, min_points: int):
    base = (
        MarketCandle.lifecycle_id == lifecycle_id,
        MarketCandle.candle_basis == "spot_state",
        MarketCandle.interval == "5m",
    )
    if evaluated_until is None:
        return session.scalars(select(MarketCandle).where(*base).order_by(MarketCandle.bucket_start)).all()
    frontier = evaluated_until - width
    prior = list(
        session.scalars(
            select(MarketCandle)
            .where(*base, MarketCandle.bucket_start <= frontier)
            .order_by(MarketCandle.bucket_start.desc())
            .limit(int(min_points) + 1)
        )
    )
    prior.reverse()
    recent = session.scalars(
        select(MarketCandle).where(*base, MarketCandle.bucket_start > frontier).order_by(MarketCandle.bucket_start)
    ).all()
    return prior + recent


def anomaly_scored_buckets(
    starts: list[datetime],
    evaluated_until: datetime | None,
    width: timedelta,
    min_points: int,
) -> list[tuple[datetime, tuple]]:
    """Buckets a pass would score, with None where a pair is not one bar apart."""
    returns = []
    for before, after in zip(starts, starts[1:]):
        returns.append((after, None if after - before != width else 1))
    scored = []
    for index in range(int(min_points), len(returns)):
        bucket = returns[index][0]
        if evaluated_until is not None and bucket + width <= evaluated_until:
            continue
        window = tuple(value for _, value in returns[index - int(min_points) : index + 1])
        scored.append((bucket, window))
    return scored


def _closed_five_minute(session: Session, end: int, previous: int | None) -> list[tuple[datetime, int]]:
    return [(start, inside[-1].number) for start, inside in _closed_buckets(session, "5m", end, previous)]


def _short(session: Session, end: int, buckets: int, label: str) -> str:
    stored = sum(1 for _ in _closed_buckets(session, "5m", end, None))
    return f"needs {buckets + 1} closed 5m buckets ({label} plus the base bucket) before an as-of bucket; {stored} are stored"


def _closed_buckets(
    session: Session, interval: str, end: int, previous: int | None
) -> Iterator[tuple[datetime, list[BlockFact]]]:
    """Yield closed buckets one at a time. Blocks are read in order and then dropped."""
    width = timedelta(seconds=WINDOW_SECONDS[interval])
    anchor = session.get(Block, end)
    if anchor is None:
        return
    end_time = anchor.block_time
    since = None if previous is None else session.get(Block, previous).block_time - width
    stream = iter(_block_facts(session, end, since, width))
    try:
        fact = next(stream)
    except StopIteration:
        return
    group = [fact]
    key = bucket_start(fact.time, interval)
    preceding: int | None = None
    for fact in stream:
        start = bucket_start(fact.time, interval)
        if start == key:
            group.append(fact)
            continue
        accepted = _closed_group(key, group, fact.number, preceding, end_time, width, since)
        if accepted is not None:
            yield accepted
        preceding = group[-1].number
        group = [fact]
        key = start
    accepted = _closed_group(key, group, None, preceding, end_time, width, since)
    if accepted is not None:
        yield accepted


def _block_facts(session: Session, end: int, since: datetime | None, width: timedelta) -> Iterator[BlockFact]:
    query = select(Block.block_number, Block.block_time, Block.spec_version).where(Block.block_number <= end).order_by(Block.block_number)
    if since is not None:
        query = query.where(Block.block_time >= since - width)
    for number, when, spec in session.execute(query).yield_per(4000):
        yield BlockFact(int(number), when, None if spec is None else int(spec))


def _closed_group(
    start: datetime,
    facts: list[BlockFact],
    following: int | None,
    preceding: int | None,
    end_time: datetime,
    width: timedelta,
    since: datetime | None,
) -> tuple[datetime, list[BlockFact]] | None:
    if start + width > end_time:
        return None
    if since is not None and start <= since:
        return None
    if facts[-1].number - facts[0].number + 1 != len(facts):
        return None
    if len({fact.spec for fact in facts}) != 1:
        return None
    if preceding != facts[0].number - 1 or following != facts[-1].number + 1:
        return None
    return start, facts


def _covered_lifecycles(session: Session, inside: list[BlockFact]) -> list[SubnetLifecycle]:
    return [lifecycle for lifecycle in _alpha_lifecycles(session, inside) if lifecycle.first_seen_block <= inside[0].number]


def _alpha_lifecycles(session: Session, inside: list[BlockFact]) -> list[SubnetLifecycle]:
    return list(
        session.scalars(
            select(SubnetLifecycle)
            .where(
                SubnetLifecycle.market_kind == "alpha_amm",
                SubnetLifecycle.first_seen_block <= inside[-1].number,
                or_(SubnetLifecycle.ended_block.is_(None), SubnetLifecycle.ended_block > inside[0].number),
            )
            .order_by(SubnetLifecycle.id)
        )
    )


def _pools(session: Session, inside: list[BlockFact]) -> dict[int, PoolRollup]:
    """One aggregate row per lifecycle. The block range is not copied into the session."""
    if not inside:
        return {}
    rows = session.execute(
        text(
            "WITH span AS ("
            " SELECT lifecycle_id, count(*) AS n, count(spot_price_rao) AS priced,"
            " min(spot_price_rao) AS low_spot, max(spot_price_rao) AS high_spot,"
            " min(block_number) AS first_block, max(block_number) AS last_block,"
            " bool_and(tao_in_emission_rao IS NOT NULL) AS tao_in_full,"
            " bool_and(alpha_in_emission_rao IS NOT NULL) AS alpha_in_full,"
            " bool_and(alpha_out_emission_rao IS NOT NULL) AS alpha_out_full,"
            " sum(tao_in_emission_rao) AS tao_in_sum,"
            " sum(alpha_in_emission_rao) AS alpha_in_sum,"
            " sum(alpha_out_emission_rao) AS alpha_out_sum"
            " FROM btis.subnet_pool_snapshots"
            " WHERE block_number BETWEEN :lo AND :hi"
            " GROUP BY lifecycle_id"
            ") "
            "SELECT span.lifecycle_id, span.n, span.priced, span.low_spot, span.high_spot,"
            " span.tao_in_full, span.alpha_in_full, span.alpha_out_full,"
            " span.tao_in_sum, span.alpha_in_sum, span.alpha_out_sum,"
            " first_row.spot_price_rao AS open_spot, first_row.tao_reserve_rao AS first_tao,"
            " last_row.spot_price_rao AS close_spot, last_row.tao_reserve_rao AS last_tao"
            " FROM span"
            " JOIN btis.subnet_pool_snapshots AS first_row"
            " ON first_row.lifecycle_id = span.lifecycle_id AND first_row.block_number = span.first_block"
            " JOIN btis.subnet_pool_snapshots AS last_row"
            " ON last_row.lifecycle_id = span.lifecycle_id AND last_row.block_number = span.last_block"
        ),
        {"lo": inside[0].number, "hi": inside[-1].number},
    ).mappings()
    grouped: dict[int, PoolRollup] = {}
    for row in rows:
        grouped[int(row["lifecycle_id"])] = PoolRollup(
            rows=int(row["n"]),
            priced=int(row["priced"]),
            low_spot=_int(row["low_spot"]),
            high_spot=_int(row["high_spot"]),
            open_spot=_int(row["open_spot"]),
            close_spot=_int(row["close_spot"]),
            first_tao=_int(row["first_tao"]),
            last_tao=_int(row["last_tao"]),
            tao_in=None if row["tao_in_full"] is not True else _int(row["tao_in_sum"]),
            alpha_in=None if row["alpha_in_full"] is not True else _int(row["alpha_in_sum"]),
            alpha_out=None if row["alpha_out_full"] is not True else _int(row["alpha_out_sum"]),
        )
    return grouped


def _stored_trades(session: Session, first: int, last: int) -> dict[int, list[ClassifiedTrade]]:
    grouped: dict[int, list[ClassifiedTrade]] = {}
    rows = session.scalars(
        select(MarketTransaction)
        .where(MarketTransaction.block_number.between(first, last))
        .order_by(MarketTransaction.block_number, MarketTransaction.event_index)
    ).yield_per(1000)
    for row in rows:
        grouped.setdefault(row.lifecycle_id, []).append(_trade(row))
        session.expunge(row)
    return grouped


def _unclassified(session: Session, first: int, last: int) -> set[int]:
    """Lifecycles with a stake event that has no trade row. Their flow is not a complete scan."""
    missing: set[int] = set()
    for event in _iter_events(session, first, last):
        if event.module != "SubtensorModule" or event.event_name not in STAKE_EVENTS:
            continue
        if session.get(MarketTransaction, (event.block_number, event.event_index)) is not None:
            continue
        if not isinstance(event.attributes, list) or len(event.attributes) < 6:
            continue
        lifecycle = _lifecycle_at(session, int(event.attributes[4]), event.block_number)
        if lifecycle is not None:
            missing.add(lifecycle.id)
    return missing


def _trade(row: MarketTransaction) -> ClassifiedTrade:
    tao = int(row.tao_rao)
    alpha = int(row.alpha_rao)
    fee = int(row.fee_rao)
    if row.tx_type == "alpha_buy":
        net = tao - fee
        execution = (net, alpha)
    elif row.tx_type == "alpha_sell":
        net = None
        execution = (tao, alpha + fee)
    else:
        net = None
        execution = (None, None)
    return ClassifiedTrade(
        tx_type=row.tx_type,
        coldkey=row.coldkey,
        hotkey=row.hotkey,
        tao_rao=tao,
        alpha_rao=alpha,
        fee_rao=fee,
        tao_gross_rao=_int(row.tao_gross_rao),
        alpha_gross_rao=_int(row.alpha_gross_rao),
        tao_net_rao=net,
        fee_asset=row.fee_asset,
        formula_version=row.formula_version,
        execution_tao_rao=execution[0],
        execution_alpha_rao=execution[1],
        execution_price_rao=None if execution[0] is None else execution_price_rao(execution[0], execution[1]),
    )


def _iter_events(session: Session, first: int, last: int) -> Iterator[BlockchainEvent]:
    rows = session.scalars(
        select(BlockchainEvent)
        .where(BlockchainEvent.block_number.between(first, last))
        .order_by(BlockchainEvent.block_number, BlockchainEvent.event_index)
    ).yield_per(1000)
    for row in rows:
        yield row
        session.expunge(row)


def _companion_names(session: Session, block_number: int, extrinsic_index: int | None) -> frozenset[str]:
    if extrinsic_index is None:
        return frozenset()
    names = session.execute(
        select(BlockchainEvent.event_name).where(
            BlockchainEvent.block_number == block_number,
            BlockchainEvent.extrinsic_index == extrinsic_index,
        )
    )
    return frozenset(name for (name,) in names)


def _spec_at(session: Session, block_number: int) -> int | None:
    spec = session.execute(select(Block.spec_version).where(Block.block_number == block_number)).scalar()
    return None if spec is None else int(spec)


def _block_time(session: Session, cache: dict[int, datetime], block_number: int) -> datetime:
    if block_number not in cache:
        cache[block_number] = session.execute(select(Block.block_time).where(Block.block_number == block_number)).scalar_one()
    return cache[block_number]


def _wrote_ingestion(session: Session, marker: tuple[int | None, str | None]) -> bool:
    """True when this session wrote live_blocks. Another transaction's commit does not count."""
    identity = getattr(session, "identity_map", None)
    if identity is None:
        return False
    for obj in list(identity.values()):
        if not isinstance(obj, CollectionCheckpoint) or obj.stream != INGESTION:
            continue
        state = sa_inspect(obj)
        if state.expired:
            continue
        if session.is_modified(obj, include_collections=False):
            return True
        if (obj.last_block, obj.last_hash) != marker:
            return True
    for obj in list(session.new) + list(session.deleted):
        if isinstance(obj, CollectionCheckpoint) and obj.stream == INGESTION:
            return True
    return False


def _done(session: Session, result: ModuleResult, marker: tuple[int | None, str | None] | None = None) -> ModuleResult:
    if marker is not None and _wrote_ingestion(session, marker):
        raise RuntimeError("analytics pipeline changed the ingestion checkpoint")
    session.flush()
    session.expunge_all()
    return result


def _lifecycle_at(session: Session, netuid: int, block_number: int) -> SubnetLifecycle | None:
    return session.scalars(
        select(SubnetLifecycle)
        .where(
            SubnetLifecycle.netuid == netuid,
            SubnetLifecycle.first_seen_block <= block_number,
            or_(SubnetLifecycle.ended_block.is_(None), SubnetLifecycle.ended_block > block_number),
        )
        .order_by(SubnetLifecycle.first_seen_block.desc())
        .limit(1)
    ).first()


def _issue(session: Session, event: BlockchainEvent, code: str, detail: str) -> None:
    session.add(
        DataQualityIssue(
            block_number=event.block_number,
            object_type="market_transactions",
            object_key={"block_number": event.block_number, "event_index": event.event_index},
            issue_code=code,
            severity="high",
            raw={"event_name": event.event_name, "attributes": event.attributes},
            status="quarantined",
            detail=detail,
        )
    )
    session.flush()


def _intervals(settings: Settings) -> list[str]:
    return [window for window in settings.btas.windows if window in WINDOW_SECONDS]


def _partition(session: Session, end: int, bucket: datetime) -> None:
    ensure_upcoming_partitions(session.connection(), anchor_block=end, anchor_time=bucket)


def _last(session: Session, stream: str) -> int | None:
    row = session.get(CollectionCheckpoint, stream)
    return None if row is None else row.last_block


def _advance(session: Session, stream: str, end: int, moment: datetime) -> None:
    block = session.get(Block, end)
    row = session.get(CollectionCheckpoint, stream)
    if row is None:
        row = CollectionCheckpoint(stream=stream)
        session.add(row)
    row.last_block = end
    row.last_hash = block.block_hash
    row.spec_version = block.spec_version
    row.updated_at = moment
    session.flush()


def _health(session: Session, stream: str, status: str, last_block: int | None, detail: str | None, moment: datetime) -> None:
    process = HEALTH_PREFIX + stream
    row = session.get(SystemHealth, (process, moment))
    if row is None:
        row = SystemHealth(process=process, sampled_at=moment)
        session.add(row)
    row.committed_height = last_block
    row.database_ok = True
    if status == PROCESSED:
        row.last_error = detail if detail is not None and detail.startswith("skipped:") else None
    else:
        row.last_error = f"{status}: {detail or ''}".rstrip(": ")
    session.flush()


def _total(series: list[SubnetPoolSnapshot], name: str, complete: bool) -> int | None:
    values = [getattr(row, name) for row in series]
    if not complete or any(value is None for value in values):
        return None
    return sum(int(value) for value in values)


def _int(value: Decimal | None) -> int | None:
    return None if value is None else int(value)
