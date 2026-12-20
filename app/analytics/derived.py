"""Regime, correlation, and score passes at as-of buckets. METHODS_PROPOSAL.md sections 2 to 5.

Each pass reads rows with `block_number <= as_of_block`, or buckets that closed by that block. Nothing here is
fitted on later data. A NULL input stays NULL.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.analytics.correlation import (
    REGIME_VERSION,
    baseline_sigma,
    bucket_pairs,
    classify,
    correlation_row,
    index_returns,
    log_return,
    regime_row,
    regime_stats,
    store_correlation,
    store_regime,
)
from app.analytics.publication_store import seal_stored_block
from app.analytics.scoring import RANKED_FACTORS, SCORE_VERSION, assign_ranks, percentiles, regime_factor, score_rows, store_scores
from app.config.settings import BUCKET_SECONDS, DURATION_SECONDS, CorrelationSettings, RegimeSettings, ScoringSettings
from app.database.models import Block, MarketCandle, MarketRegime, SubnetLifecycle
from app.processing.anomalies import percent_change

RAO_PER_TAO = Decimal(1_000_000_000)
BUCKET = timedelta(seconds=BUCKET_SECONDS)


@dataclass(frozen=True)
class AsOf:
    bucket_start: datetime
    block: int

    @property
    def end(self) -> datetime:
        return self.bucket_start + BUCKET


@dataclass(frozen=True)
class PassResult:
    rows: int
    evaluated: int


def indicators(session: Session, settings, end: int, previous: int | None) -> PassResult:
    """Publish 5-minute spot indicators. The analytics schedule calls this with the candle checkpoint."""
    from app.analytics.indicators.compute import publish_spot_indicators

    rows = publish_spot_indicators(
        session,
        version=settings.version,
        interval=settings.interval,
        end=end,
        previous=previous,
        sma_length=settings.bollinger_length,
        ema_lengths=settings.ema_lengths,
        rsi_length=settings.rsi_length,
        macd_fast=settings.macd_fast,
        macd_slow=settings.macd_slow,
        macd_signal=settings.macd_signal,
        bollinger_length=settings.bollinger_length,
        bollinger_stdev=settings.bollinger_stdev,
        atr_length=settings.atr_length,
        incremental=settings.incremental,
        warmup_bars=settings.warmup_bars,
    )
    return PassResult(rows, rows)


def aligned_points(closed: list[tuple[datetime, int]], every_buckets: int) -> list[AsOf]:
    """Closed 5m buckets whose end is a multiple of `every_buckets * 5m` since the epoch."""
    step = every_buckets * BUCKET_SECONDS
    return [AsOf(start, block) for start, block in closed if int((start + BUCKET).timestamp()) % step == 0]


def regimes(session: Session, settings: RegimeSettings, points: list[AsOf]) -> PassResult:
    first_time = _first_block_time(session)
    n = settings.lookback_buckets
    span = timedelta(seconds=n * BUCKET_SECONDS)
    rows = 0
    evaluated = 0
    for point in points:
        base = point.bucket_start - span
        if first_time is None or first_time > base:
            continue
        evaluated += 1
        lifecycles = _open_lifecycles(session, point.block)
        earliest = base - span * settings.vol_baseline_windows
        closes = _closes(session, [lifecycle.id for lifecycle in lifecycles], "5m", earliest, point.bucket_start)
        fresh = _fresh(session, point.block, settings.max_spot_age_blocks)
        windows = {
            lifecycle.id: [_log_window(closes.get(lifecycle.id, {}), point.bucket_start - span * k, n) for k in range(settings.vol_baseline_windows + 1)]
            for lifecycle in lifecycles
        }
        labels: dict[str, int] = {}
        for lifecycle in lifecycles:
            series = windows[lifecycle.id]
            stats = regime_stats(series[0], n)
            label, volatility, evidence = classify(
                stats,
                sigma_base=baseline_sigma(series[1:], n, settings),
                settings=settings,
                stale=lifecycle.id not in fresh,
                seen=_seen_by(session, lifecycle, base, first_time),
            )
            labels[label] = labels.get(label, 0) + 1
            rows += store_regime(
                session, regime_row("subnet", lifecycle.id, point.block, label=label, volatility_label=volatility, evidence=evidence)
            )
        rows += _global_regime(session, settings, point, lifecycles, windows, labels)
        session.flush()
    return PassResult(rows, evaluated)


def correlations(session: Session, settings: CorrelationSettings, points_by_window: dict[str, list[AsOf]]) -> PassResult:
    first_time = _first_block_time(session)
    rows = 0
    evaluated = 0
    for window, points in points_by_window.items():
        interval = settings.windows[window]
        step = timedelta(seconds=DURATION_SECONDS[interval])
        expected = DURATION_SECONDS[window] // DURATION_SECONDS[interval]
        min_observations = max(settings.min_observations_floor, math.ceil(settings.min_coverage * expected))
        min_active = math.ceil(settings.min_active_fraction * expected)
        for point in points:
            last = point.end - step
            base = last - step * expected
            if first_time is None or first_time > base:
                continue
            evaluated += 1
            reserves = _reserves_at(session, point.block)
            universe = sorted(
                (lifecycle.id for lifecycle in _open_lifecycles(session, point.block) if reserves.get(lifecycle.id)),
                key=lambda key: (-reserves[key], key),
            )[: settings.universe_top_by_reserve]
            closes = _closes(session, universe, interval, base, last)
            returns = {key: _simple_returns(closes.get(key, {}), base, expected, step) for key in universe}
            context = {"interval": interval, "expected": expected, "basis_series": "spot_state close"}
            ordered = sorted(universe)
            for index, left in enumerate(ordered):
                for right in ordered[index + 1 :]:
                    pairs = bucket_pairs(returns[left], returns[right])
                    for method in settings.methods:
                        store_correlation(
                            session,
                            correlation_row(
                                left,
                                right,
                                pairs,
                                method=method,
                                basis="alpha_tao",
                                window=window,
                                as_of_block=point.block,
                                min_observations=min_observations,
                                min_active=min_active,
                                context=context,
                            ),
                        )
                        rows += 1
            session.flush()
    return PassResult(rows, evaluated)


def scores(session: Session, settings: ScoringSettings, weights: dict[str, int], points: list[AsOf]) -> PassResult:
    first_time = _first_block_time(session)
    n = settings.lookback_buckets
    span = timedelta(seconds=n * BUCKET_SECONDS)
    rows = 0
    evaluated = 0
    for point in points:
        base = point.bucket_start - span
        if first_time is None or first_time > base:
            continue
        evaluated += 1
        first_bucket = base + BUCKET
        start_block = _last_block_before(session, first_bucket)
        lifecycles = _open_lifecycles(session, point.block)
        keys = [lifecycle.id for lifecycle in lifecycles]
        closes = _closes(session, keys, "5m", base, point.bucket_start)
        buckets_seen = {bucket for series in closes.values() for bucket in series}
        complete = Decimal(len([bucket for bucket in buckets_seen if bucket >= first_bucket])) >= settings.min_bucket_coverage * n
        needed = math.ceil(settings.min_bucket_coverage * n)
        flows = _flow_sums(session, first_bucket, point.bucket_start)
        whales = _whale_sums(session, first_bucket, point.end)
        start_reserves = {} if start_block is None else _reserves_at(session, start_block)
        reserves = _reserves_at(session, point.block)
        fresh = _fresh(session, point.block, settings.max_spot_age_blocks)
        emissions = {} if start_block is None else _emission_means(session, start_block + 1, point.block)
        flagged = _quality_lifecycles(session, (start_block or point.block) + 1, point.block) if settings.quality_gate else set()
        regime_rows = {
            row.lifecycle_id: row
            for row in session.scalars(
                select(MarketRegime).where(
                    MarketRegime.scope == "subnet",
                    MarketRegime.as_of_block == point.block,
                    MarketRegime.model_version == REGIME_VERSION,
                )
            )
        }
        raw: dict[int, dict[str, Decimal | None]] = {}
        gates: dict[int, str | None] = {}
        for lifecycle in lifecycles:
            key = lifecycle.id
            series = closes.get(key, {})
            start_reserve = start_reserves.get(key)
            flow = flows.get(key)
            scanned = flow is not None and flow["net_count"] >= needed
            traded = flow is not None and flow["buy_count"] >= needed and flow["sell_count"] >= needed
            divisor = start_reserve if start_reserve else None
            momentum = _momentum(series, base, n)
            whale = whales.get(key, {"buy": Decimal(0), "sell": Decimal(0), "unvalued": 0})
            raw[key] = {
                "capital_flow": flow["net"] / divisor if scanned and divisor else None,
                "price_momentum": momentum,
                "whale_behavior": (whale["buy"] - whale["sell"]) / divisor if scanned and divisor and not whale["unvalued"] else None,
                "trading_volume": (flow["buy"] + flow["sell"]) / divisor if traded and divisor else None,
                "liquidity": reserves.get(key),
                "subnet_fundamentals": emissions.get(key),
            }
            active = sum(1 for value in _simple_returns(series, base, n, BUCKET).values() if value not in (None, Decimal(0)))
            reserve = reserves.get(key)
            if not complete or not _seen_by(session, lifecycle, base, first_time):
                gates[key] = "insufficient_history"
            elif key not in fresh or reserve is None:
                gates[key] = "stale_spot"
            elif active < settings.min_active_returns:
                gates[key] = "inactive_price"
            elif reserve < settings.min_reserve_tao * RAO_PER_TAO:
                gates[key] = "below_min_reserve"
            elif key in flagged:
                gates[key] = "quality_issue"
            else:
                gates[key] = None
        universe = [key for key in raw if gates[key] is None and all(raw[key][name] is not None for name in RANKED_FACTORS)]
        if len(universe) < settings.min_universe:
            for key in universe:
                gates[key] = "universe_too_small"
            ranked = {name: {} for name in RANKED_FACTORS}
        else:
            ranked = {name: percentiles({key: raw[key][name] for key in universe}) for name in RANKED_FACTORS}
        built = []
        for lifecycle in lifecycles:
            key = lifecycle.id
            regime = regime_rows.get(key)
            label = None if regime is None else regime.label
            reason = None if regime is None or not regime.evidence else regime.evidence.get("reason")
            factors: dict[str, Decimal | None] = {name: ranked[name].get(key) for name in RANKED_FACTORS}
            factors["market_regime"] = regime_factor(label, reason, settings.regime_factor) if gates[key] is None else None
            evidence: dict[str, dict] = {
                name: {"raw": _text(raw[key][name]), "universe": len(universe), "lookback": settings.lookback} for name in RANKED_FACTORS
            }
            evidence["market_regime"] = {"label": label, "reason": reason, "regime_version": REGIME_VERSION}
            built.append(
                score_rows(
                    key,
                    point.block,
                    factors,
                    weights,
                    market_kind=lifecycle.market_kind,
                    gate=gates[key],
                    evidence=evidence,
                    version=SCORE_VERSION,
                )
            )
        assign_ranks([row for row, _ in built])
        for row, components in built:
            store_scores(session, row, components)
            rows += 1
        seal_stored_block(session, point.block, SCORE_VERSION)
        session.flush()
    return PassResult(rows, evaluated)


def _global_regime(
    session: Session,
    settings: RegimeSettings,
    point: AsOf,
    lifecycles: list[SubnetLifecycle],
    windows: dict[int, list[list[Decimal | None]]],
    labels: dict[str, int],
) -> int:
    n = settings.lookback_buckets
    span = timedelta(seconds=n * BUCKET_SECONDS)
    indexes: list[tuple[list[Decimal], Decimal, int]] = []
    for k in range(settings.vol_baseline_windows + 1):
        first_bucket = point.bucket_start - span * (k + 1) + BUCKET
        start_block = _last_block_before(session, first_bucket)
        reserves = {} if start_block is None else _reserves_at(session, start_block)
        total = sum((value for key, value in reserves.items() if key in windows and value), Decimal(0))
        complete = {
            key: series[k]
            for key, series in windows.items()
            if reserves.get(key) and all(value is not None for value in series[k])
        }
        covered = sum((reserves[key] for key in complete), Decimal(0))
        share = covered / total if total else Decimal(0)
        indexes.append((index_returns(complete, {key: reserves[key] for key in complete}), share, len(complete)))
    current, share, size = indexes[0]
    enough = share >= settings.global_min_reserve_share
    stats = regime_stats(current if enough else [], n)
    baseline_windows = [series if part >= settings.global_min_reserve_share else [] for series, part, _ in indexes[1:]]
    label, volatility, evidence = classify(
        stats,
        sigma_base=baseline_sigma(baseline_windows, n, settings),
        settings=settings,
        coverage_reason="insufficient_coverage",
    )
    evidence.update({"reserve_share": str(share), "universe": size, "breadth": dict(sorted(labels.items())), "weights": "tao_reserve_at_window_start"})
    return store_regime(session, regime_row("global", None, point.block, label=label, volatility_label=volatility, evidence=evidence))


def _log_window(closes: dict[datetime, Decimal | None], last_bucket: datetime, n: int) -> list[Decimal | None]:
    """The n log returns ending at `last_bucket`. A return needs both closes; a missing one is NULL."""
    values = []
    for offset in range(n - 1, -1, -1):
        bucket = last_bucket - BUCKET * offset
        values.append(log_return(closes.get(bucket), closes.get(bucket - BUCKET)))
    return values


def _simple_returns(
    closes: dict[datetime, Decimal | None], base: datetime, expected: int, step: timedelta
) -> dict[datetime, Decimal | None]:
    """Simple returns for the `expected` buckets after `base`, keyed by bucket start."""
    returns = {}
    for index in range(1, expected + 1):
        bucket = base + step * index
        returns[bucket] = percent_change(closes.get(bucket), closes.get(bucket - step))
    return returns


def _momentum(closes: dict[datetime, Decimal | None], base: datetime, n: int) -> Decimal | None:
    """ln(C_T / C_0). NULL when any close in the window is missing."""
    buckets = [base + BUCKET * index for index in range(n + 1)]
    if any(closes.get(bucket) is None for bucket in buckets):
        return None
    return log_return(closes[buckets[-1]], closes[buckets[0]])


def _closes(session: Session, keys: list[int], interval: str, first: datetime, last: datetime) -> dict[int, dict[datetime, Decimal | None]]:
    grouped: dict[int, dict[datetime, Decimal | None]] = {}
    if not keys:
        return grouped
    for row in session.scalars(
        select(MarketCandle).where(
            MarketCandle.candle_basis == "spot_state",
            MarketCandle.interval == interval,
            MarketCandle.bucket_start.between(first, last),
            MarketCandle.lifecycle_id.in_(keys),
        )
    ):
        grouped.setdefault(row.lifecycle_id, {})[row.bucket_start] = row.close_price_rao
    return grouped


def _open_lifecycles(session: Session, block: int) -> list[SubnetLifecycle]:
    return list(
        session.scalars(
            select(SubnetLifecycle)
            .where(
                SubnetLifecycle.market_kind == "alpha_amm",
                SubnetLifecycle.first_seen_block <= block,
                or_(SubnetLifecycle.ended_block.is_(None), SubnetLifecycle.ended_block > block),
            )
            .order_by(SubnetLifecycle.id)
        )
    )


def _seen_by(session: Session, lifecycle: SubnetLifecycle, moment: datetime, first_time: datetime | None) -> bool:
    """True when the lifecycle was already observed at `moment`, so its window holds no pre-registration data."""
    block = session.get(Block, lifecycle.first_seen_block)
    if block is not None:
        return block.block_time <= moment
    first = session.scalars(select(Block.block_number).order_by(Block.block_number).limit(1)).first()
    return first is not None and lifecycle.first_seen_block < first and first_time is not None and first_time <= moment


def _first_block_time(session: Session) -> datetime | None:
    return session.scalars(select(Block.block_time).order_by(Block.block_number).limit(1)).first()


def _last_block_before(session: Session, moment: datetime) -> int | None:
    return session.scalars(
        select(Block.block_number).where(Block.block_time < moment).order_by(Block.block_number.desc()).limit(1)
    ).first()


def _rows(session: Session, sql: str, params: dict) -> list[tuple]:
    return [tuple(row) for row in session.connection().exec_driver_sql(sql, params)]


def _reserves_at(session: Session, block: int) -> dict[int, Decimal]:
    return {
        key: Decimal(value)
        for key, value in _rows(
            session,
            "SELECT lifecycle_id, tao_reserve_rao FROM btis.subnet_pool_snapshots "
            "WHERE block_number = %(block)s AND tao_reserve_rao IS NOT NULL",
            {"block": block},
        )
    }


def _fresh(session: Session, block: int, max_age: int) -> set[int]:
    return {
        key
        for (key,) in _rows(
            session,
            "SELECT DISTINCT lifecycle_id FROM btis.subnet_pool_snapshots "
            "WHERE block_number BETWEEN %(low)s AND %(high)s AND spot_price_rao IS NOT NULL",
            {"low": block - max_age, "high": block},
        )
    }


def _flow_sums(session: Session, first: datetime, last: datetime) -> dict[int, dict]:
    return {
        key: {
            "net": Decimal(net or 0),
            "buy": Decimal(buy or 0),
            "sell": Decimal(sell or 0),
            "net_count": net_count,
            "buy_count": buy_count,
            "sell_count": sell_count,
        }
        for key, net, buy, sell, net_count, buy_count, sell_count in _rows(
            session,
            "SELECT lifecycle_id, sum(user_net_tao_rao), sum(user_buy_tao_rao), sum(user_sell_tao_rao), "
            "count(user_net_tao_rao), count(user_buy_tao_rao), count(user_sell_tao_rao) "
            "FROM btis.capital_flows WHERE interval = '5m' AND bucket_start BETWEEN %(first)s AND %(last)s "
            "GROUP BY lifecycle_id",
            {"first": first, "last": last},
        )
    }


def _whale_sums(session: Session, first: datetime, end: datetime) -> dict[int, dict]:
    """Net whale value per lifecycle. A trade that crossed several thresholds counts once."""
    totals: dict[int, dict] = {}
    for key, event_type, value in _rows(
        session,
        "SELECT DISTINCT ON (block_number, event_index) lifecycle_id, event_type, value_tao_rao "
        "FROM btis.whale_events WHERE lifecycle_id IS NOT NULL AND event_type IN ('large_buy', 'large_sell') "
        "AND event_time >= %(first)s AND event_time < %(end)s ORDER BY block_number, event_index, id",
        {"first": first, "end": end},
    ):
        entry = totals.setdefault(key, {"buy": Decimal(0), "sell": Decimal(0), "unvalued": 0})
        if value is None:
            entry["unvalued"] += 1
        else:
            entry["buy" if event_type == "large_buy" else "sell"] += Decimal(value)
    return totals


def _emission_means(session: Session, first: int, last: int) -> dict[int, Decimal]:
    """Mean `tao_in_emission_rao` per block. A lifecycle missing a block or a value gets no mean."""
    expected = last - first + 1
    return {
        key: Decimal(total) / Decimal(expected)
        for key, total, observed in _rows(
            session,
            "SELECT lifecycle_id, sum(tao_in_emission_rao), count(tao_in_emission_rao) "
            "FROM btis.subnet_pool_snapshots WHERE block_number BETWEEN %(first)s AND %(last)s GROUP BY lifecycle_id",
            {"first": first, "last": last},
        )
        if observed == expected and total is not None
    }


def _quality_lifecycles(session: Session, first: int, last: int) -> set[int]:
    """Lifecycles named by, or owning the event of, an open or quarantined issue on a block in the window."""
    flagged: set[int] = set()
    for block, key, netuid in _rows(
        session,
        "SELECT block_number, (object_key->>'lifecycle_id')::bigint, "
        "CASE WHEN jsonb_typeof(raw->'attributes') = 'array' AND jsonb_array_length(raw->'attributes') > 4 "
        "THEN (raw->'attributes'->>4)::int END "
        "FROM btis.data_quality_issues WHERE status IN ('open', 'quarantined') AND block_number BETWEEN %(first)s AND %(last)s",
        {"first": first, "last": last},
    ):
        if key is not None:
            flagged.add(int(key))
        elif netuid is not None:
            lifecycle = session.scalars(
                select(SubnetLifecycle.id)
                .where(
                    SubnetLifecycle.netuid == netuid,
                    SubnetLifecycle.first_seen_block <= block,
                    or_(SubnetLifecycle.ended_block.is_(None), SubnetLifecycle.ended_block > block),
                )
                .order_by(SubnetLifecycle.first_seen_block.desc())
                .limit(1)
            ).first()
            if lifecycle is not None:
                flagged.add(lifecycle)
    return flagged


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)
