"""Ordered BTAS pass over stored blocks. A module writes its checkpoint only after its rows are stored."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable

from sqlalchemy import func, or_, select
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


@dataclass(frozen=True)
class BlockFact:
    number: int
    time: datetime
    spec: int | None


@dataclass(frozen=True)
class Outcome:
    status: str
    rows: int
    detail: str | None = None


Step = Callable[[Session, Settings, int, int, int | None, datetime], Outcome]


def run_pipeline(session: Session, settings: Settings, *, now: datetime | None = None) -> list[ModuleResult]:
    """Trades, then candles, flows, and whales, then anomalies. No ingestion checkpoint means no work."""
    moment = now or datetime.now(timezone.utc)
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    if ingestion is None or ingestion.last_block is None:
        return []
    target = ingestion.last_block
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
        results[stream] = _run(session, settings, stream, segment, limit, step, moment)
    current = session.get(CollectionCheckpoint, INGESTION)
    if current is None or (current.last_block, current.last_hash) != marker:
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
    if row.last_error is None:
        return PROCESSED, None
    code, _, detail = row.last_error.partition(": ")
    return code, detail or None


def _run(
    session: Session,
    settings: Settings,
    stream: str,
    segment: Segment,
    limit: int,
    step: Step,
    moment: datetime,
) -> ModuleResult:
    previous = _last(session, stream)
    limit = min(limit, segment.last)
    if previous is not None and previous >= limit:
        return ModuleResult(stream, UP_TO_DATE, previous, 0)
    start = segment.first if previous is None or previous < segment.first else previous + 1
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
        return ModuleResult(stream, UNSUPPORTED, previous, 0, unsupported)
    try:
        with session.begin_nested():
            outcome = step(session, settings, start, end, previous, moment)
            if outcome.status == PROCESSED:
                _advance(session, stream, end, moment)
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"[:500]
        _health(session, stream, FAILED, previous, detail, moment)
        return ModuleResult(stream, FAILED, previous, 0, detail)
    if outcome.status != PROCESSED:
        _health(session, stream, outcome.status, previous, outcome.detail, moment)
        return ModuleResult(stream, outcome.status, previous, outcome.rows, outcome.detail)
    if unsupported is not None:
        _health(session, stream, UNSUPPORTED, end, unsupported, moment)
        return ModuleResult(stream, UNSUPPORTED, end, outcome.rows, unsupported)
    _health(session, stream, PROCESSED, end, None, moment)
    return ModuleResult(stream, PROCESSED, end, outcome.rows)


def _bind_unseen_specs(session: Session, start: int, end: int) -> None:
    """Bind a stored COMPATIBLE decoder when this window contains a spec this process has not loaded."""
    from app.blockchain.adaptation import load_compatible
    from app.blockchain.runtimes import EXTRA, PROFILES

    specs = session.scalars(select(Block.spec_version).where(Block.block_number.between(start, end)))
    if any(spec is not None and spec not in PROFILES and spec not in EXTRA for spec in specs):
        load_compatible(session)


def _trades(session: Session, settings: Settings, start: int, end: int, previous: int | None, moment: datetime) -> Outcome:
    specs = {row.block_number: row.spec_version for row in session.scalars(select(Block).where(Block.block_number.between(start, end)))}
    events = _events(session, start, end)
    companions: dict[tuple[int, int], set[str]] = {}
    for event in events:
        if event.extrinsic_index is not None:
            companions.setdefault((event.block_number, event.extrinsic_index), set()).add(event.event_name)
    stored = 0
    for event in events:
        if event.module != "SubtensorModule" or event.event_name not in STAKE_EVENTS:
            continue
        if session.get(MarketTransaction, (event.block_number, event.event_index)) is not None:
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
            companion_events=frozenset(companions.get((event.block_number, event.extrinsic_index), set())),
            spot_price_rao=None if pool is None or pool.spot_price_rao is None else int(pool.spot_price_rao),
            # Root rows do not read the fee rate.
            fee_rate=FEE_RATE if fee_rate is None else fee_rate,
            spec_version=specs[event.block_number],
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
                series = pools.get(lifecycle.id, [])
                prices = [int(row.spot_price_rao) for row in series]
                if len(series) != len(inside) or any(row.spot_price_rao is None for row in series):
                    prices = []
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
                series = pools.get(lifecycle.id, [])
                complete = len(series) == len(inside)
                rows = trades.get(lifecycle.id, [])
                inputs.append(
                    FlowInput(
                        lifecycle_id=lifecycle.id,
                        scanned=lifecycle.first_seen_block <= inside[0].number and lifecycle.id not in unscanned,
                        buys=[trade for trade in rows if trade.tx_type == "alpha_buy"],
                        sells=[trade for trade in rows if trade.tx_type == "alpha_sell"],
                        transfer_tao_equivalent_rao=sum(trade.tao_rao for trade in rows if trade.tx_type == "stake_transfer"),
                        reserve_first_rao=_int(series[0].tao_reserve_rao) if complete else None,
                        reserve_last_rao=_int(series[-1].tao_reserve_rao) if complete else None,
                        emission_tao_in_rao=_total(series, "tao_in_emission_rao", complete),
                        emission_alpha_in_rao=_total(series, "alpha_in_emission_rao", complete),
                        emission_alpha_out_rao=_total(series, "alpha_out_emission_rao", complete),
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
    times = {row.block_number: row.block_time for row in session.scalars(select(Block).where(Block.block_number.between(start, end)))}
    stored = 0
    prior_sizes: dict[int, list[int]] = {}
    for row in session.scalars(
        select(MarketTransaction)
        .where(MarketTransaction.block_number.between(start, end))
        .order_by(MarketTransaction.block_number, MarketTransaction.event_index)
    ):
        trade = _trade(row)
        pool = session.get(SubnetPoolSnapshot, (row.block_number, row.lifecycle_id))
        reserve = None if pool is None else _int(pool.tao_reserve_rao)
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
                event_time=times[row.block_number],
                lifecycle_id=row.lifecycle_id,
            )
    for event in _events(session, start, end):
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
                event_time=times[event.block_number],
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
        candles = session.scalars(
            select(MarketCandle)
            .where(
                MarketCandle.lifecycle_id == lifecycle.id,
                MarketCandle.candle_basis == "spot_state",
                MarketCandle.interval == "5m",
            )
            .order_by(MarketCandle.bucket_start)
        ).all()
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


def _closed_five_minute(session: Session, end: int, previous: int | None) -> list[tuple[datetime, int]]:
    return [(start, inside[-1].number) for start, inside in _closed_buckets(session, "5m", end, previous)]


def _short(session: Session, end: int, buckets: int, label: str) -> str:
    stored = len(_closed_buckets(session, "5m", end, None))
    return f"needs {buckets + 1} closed 5m buckets ({label} plus the base bucket) before an as-of bucket; {stored} are stored"


def _closed_buckets(
    session: Session, interval: str, end: int, previous: int | None
) -> list[tuple[datetime, list[BlockFact]]]:
    """Buckets that closed by `end` and whose every height is stored, including one block on each side."""
    width = timedelta(seconds=WINDOW_SECONDS[interval])
    end_time = session.get(Block, end).block_time
    since = None if previous is None else session.get(Block, previous).block_time - width
    query = select(Block).where(Block.block_number <= end).order_by(Block.block_number)
    if since is not None:
        query = query.where(Block.block_time >= since - width)
    facts = [BlockFact(row.block_number, row.block_time, row.spec_version) for row in session.scalars(query)]
    grouped: dict[datetime, list[BlockFact]] = {}
    for fact in facts:
        grouped.setdefault(bucket_start(fact.time, interval), []).append(fact)
    numbers = {fact.number for fact in facts}
    closed = []
    for start, inside in sorted(grouped.items()):
        if start + width > end_time:
            continue
        if since is not None and start <= since:
            continue
        before = inside[0].number - 1
        after = inside[-1].number + 1
        if before not in numbers or after not in numbers:
            continue
        if inside[-1].number - inside[0].number + 1 != len(inside):
            continue
        if len({fact.spec for fact in inside}) != 1:
            continue
        closed.append((start, inside))
    return closed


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


def _pools(session: Session, inside: list[BlockFact]) -> dict[int, list[SubnetPoolSnapshot]]:
    grouped: dict[int, list[SubnetPoolSnapshot]] = {}
    for row in session.scalars(
        select(SubnetPoolSnapshot)
        .where(SubnetPoolSnapshot.block_number.between(inside[0].number, inside[-1].number))
        .order_by(SubnetPoolSnapshot.block_number)
    ):
        grouped.setdefault(row.lifecycle_id, []).append(row)
    return grouped


def _stored_trades(session: Session, first: int, last: int) -> dict[int, list[ClassifiedTrade]]:
    grouped: dict[int, list[ClassifiedTrade]] = {}
    for row in session.scalars(
        select(MarketTransaction)
        .where(MarketTransaction.block_number.between(first, last))
        .order_by(MarketTransaction.block_number, MarketTransaction.event_index)
    ):
        grouped.setdefault(row.lifecycle_id, []).append(_trade(row))
    return grouped


def _unclassified(session: Session, first: int, last: int) -> set[int]:
    """Lifecycles with a stake event that has no trade row. Their flow is not a complete scan."""
    missing: set[int] = set()
    for event in _events(session, first, last):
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


def _events(session: Session, first: int, last: int) -> list[BlockchainEvent]:
    return list(
        session.scalars(
            select(BlockchainEvent)
            .where(BlockchainEvent.block_number.between(first, last))
            .order_by(BlockchainEvent.block_number, BlockchainEvent.event_index)
        )
    )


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
    row.last_error = None if status == PROCESSED else f"{status}: {detail or ''}".rstrip(": ")
    session.flush()


def _total(series: list[SubnetPoolSnapshot], name: str, complete: bool) -> int | None:
    values = [getattr(row, name) for row in series]
    if not complete or any(value is None for value in values):
        return None
    return sum(int(value) for value in values)


def _int(value: Decimal | None) -> int | None:
    return None if value is None else int(value)
