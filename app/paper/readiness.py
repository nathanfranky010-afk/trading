"""Stored-data readiness for a paper replay. This does not write `live_blocks`."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.market import WINDOW_SECONDS
from app.analytics.pipeline import (
    ANOMALIES,
    CANDLES,
    CORRELATIONS,
    FLOWS,
    INGESTION,
    REGIMES,
    SCORES,
    TRADES,
    WHALES,
)
from app.blockchain.spec_gate import supported_versions
from app.config.loader import load_config
from app.config.settings import DURATION_SECONDS, Settings
from app.database.models import Block, CollectionCheckpoint
from app.database.models.btss import StrategyCheckpoint
from app.processing.candles import bucket_start
from app.strategy.registry import CONSUMER

REPLAY = "paper_replay"


@dataclass(frozen=True)
class FeatureNeed:
    name: str
    required: int | None
    unit: str
    stored: int | None
    reason: str


@dataclass(frozen=True)
class Survey:
    highest_stored: int | None
    verified_prefix_end: int | None
    ranges: tuple[tuple[int, int], ...]
    ingestion_block: int | None
    replay_block: int | None
    analytics_block: int | None
    strategy_block: int | None
    features: tuple[FeatureNeed, ...]


def historical_ready(session: Session, start: int, end: int, *, min_blocks: int) -> tuple[bool, str]:
    """A range is ready when every height is stored and the span meets the lookback."""
    if min_blocks < 1:
        return False, "lookback"
    if end < start:
        return False, "reversed_range"
    span = end - start + 1
    stored = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.block_number.between(start, end)))
        or 0
    )
    if stored != span:
        return False, "gap"
    if stored < min_blocks:
        return False, "short_history"
    return True, "ready"


def survey(session: Session, settings: Settings | None = None) -> Survey:
    """Read the stored heights and the configured windows. Nothing is written."""
    settings = settings or load_config(require_database=False)
    rows = _rows(session)
    ranges = _ranges(number for number, _moment, _spec in rows)
    highest = None if not rows else rows[-1][0]
    prefix_end = None if not ranges else ranges[0][1]
    prefix = [row for row in rows if prefix_end is not None and row[0] <= prefix_end]
    return Survey(
        highest_stored=highest,
        verified_prefix_end=prefix_end,
        ranges=ranges,
        ingestion_block=_checkpoint(session, INGESTION),
        replay_block=_checkpoint(session, REPLAY),
        analytics_block=_analytics(session, settings),
        strategy_block=_strategy(session),
        features=tuple(_features(settings, prefix)),
    )


def advance_replay(session: Session, height: int, updated_at: datetime) -> tuple[bool, str]:
    """Move the paper replay watermark only across stored, supported, warmed-up blocks."""
    rows = _rows(session)
    by_number = {number: (moment, spec) for number, moment, spec in rows}
    if height not in by_number:
        return False, "gap"
    ranges = _ranges(by_number)
    current = _checkpoint(session, REPLAY)
    if current is not None and height < current:
        return False, "reversed_range"
    start = current + 1 if current is not None else _range_start(ranges, height)
    if start is None or any(number not in by_number for number in range(start, height + 1)):
        return False, "gap"
    span = [row for row in rows if start <= row[0] <= height]
    if any(spec is None for _number, _moment, spec in span):
        return False, "incomplete"
    allowed = set(supported_versions())
    if any(spec not in allowed for _number, _moment, spec in span):
        return False, "unsupported_runtime"
    short = next((feature for feature in _features(load_config(require_database=False), span) if feature.reason == "short_history"), None)
    if short is not None:
        return False, "short_history"
    moment, spec = by_number[height]
    block = session.get(Block, height)
    row = session.get(CollectionCheckpoint, REPLAY)
    if row is None:
        row = CollectionCheckpoint(stream=REPLAY)
        session.add(row)
    row.last_block = height
    row.last_hash = None if block is None else block.block_hash
    row.spec_version = spec
    row.updated_at = updated_at
    session.flush()
    return True, "ready"


def _features(settings: Settings, rows: list[tuple[int, datetime, int | None]]) -> list[FeatureNeed]:
    end = None if not rows else rows[-1][1]
    closed = _closed(rows, "5m", end)
    needs = [
        FeatureNeed("candles", 1, "closed 5m buckets", closed, _reason(1, closed)),
        FeatureNeed("indicators", None, "not configured", None, "not_configured"),
        FeatureNeed("volatility", 3, "closed 5m buckets", closed, _reason(3, closed)),
    ]
    regime = settings.btas.regime
    scoring = settings.btas.scoring
    if regime is None:
        needs.append(FeatureNeed("regime", None, "not configured", None, "not_configured"))
        regime_depth = None
    else:
        regime_depth = regime.lookback_buckets * (regime.vol_baseline_windows + 1) + 1
        needs.append(FeatureNeed("regime", regime_depth, "closed 5m buckets", closed, _reason(regime_depth, closed)))
    if scoring is None or regime_depth is None:
        needs.append(FeatureNeed("scoring", None, "not configured", None, "not_configured"))
    else:
        own = scoring.lookback_buckets + 1
        depth = own if own > regime_depth else regime_depth
        needs.append(FeatureNeed("scoring", depth, "closed 5m buckets", closed, _reason(depth, closed)))
    correlation = settings.btas.correlation
    if correlation is None:
        needs.append(FeatureNeed("correlation", None, "not configured", None, "not_configured"))
    else:
        for window, interval in correlation.windows.items():
            expected = DURATION_SECONDS[window] // DURATION_SECONDS[interval]
            required = expected + 1
            stored = _closed(rows, interval, end)
            needs.append(FeatureNeed(f"correlation {window}", required, f"closed {interval} buckets", stored, _reason(required, stored)))
    return needs


def _reason(required: int, stored: int) -> str:
    if stored < required:
        return "short_history"
    return "ready"


def _closed(rows: list[tuple[int, datetime, int | None]], interval: str, end: datetime | None) -> int:
    if end is None:
        return 0
    width = timedelta(seconds=WINDOW_SECONDS[interval])
    numbers = {number for number, _moment, _spec in rows}
    grouped: dict[datetime, list[tuple[int, int | None]]] = {}
    for number, moment, spec in rows:
        grouped.setdefault(bucket_start(moment, interval), []).append((number, spec))
    count = 0
    for start, inside in grouped.items():
        if start + width > end:
            continue
        inside.sort()
        if inside[0][0] - 1 not in numbers or inside[-1][0] + 1 not in numbers:
            continue
        if inside[-1][0] - inside[0][0] + 1 != len(inside):
            continue
        if len({spec for _number, spec in inside}) != 1:
            continue
        count += 1
    return count


def _rows(session: Session) -> list[tuple[int, datetime, int | None]]:
    found = session.scalars(select(Block).order_by(Block.block_number)).all()
    return [(int(row.block_number), row.block_time, row.spec_version) for row in found]


def _ranges(numbers) -> tuple[tuple[int, int], ...]:
    ranges: list[tuple[int, int]] = []
    start = end = None
    for number in numbers:
        if start is None or end is None:
            start = end = number
            continue
        if number == end + 1:
            end = number
            continue
        ranges.append((start, end))
        start = end = number
    if start is not None and end is not None:
        ranges.append((start, end))
    return tuple(ranges)


def _range_start(ranges: tuple[tuple[int, int], ...], height: int) -> int | None:
    for start, end in ranges:
        if start <= height <= end:
            return start
    return None


def _checkpoint(session: Session, stream: str) -> int | None:
    row = session.get(CollectionCheckpoint, stream)
    if row is None or row.last_block is None:
        return None
    return int(row.last_block)


def _analytics(session: Session, settings: Settings) -> int | None:
    streams = [TRADES, CANDLES, FLOWS, WHALES, ANOMALIES]
    if settings.btas.regime is not None:
        streams.append(REGIMES)
    if settings.btas.correlation is not None:
        streams.append(CORRELATIONS)
    if settings.btas.scoring is not None:
        streams.extend((REGIMES, SCORES))
    lasts = [_checkpoint(session, stream) for stream in dict.fromkeys(streams)]
    if any(last is None for last in lasts):
        return None
    return min(lasts)


def _strategy(session: Session) -> int | None:
    row = session.get(StrategyCheckpoint, CONSUMER)
    if row is None or row.watermark_block is None:
        return None
    return int(row.watermark_block)
