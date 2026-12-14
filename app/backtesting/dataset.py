"""A versioned read of stored research rows. The chain is not called."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES, FLOWS, TRADES
from app.backtesting.warehouse import QUOTE_MODEL
from app.blockchain.spec_gate import supported_versions
from app.config.settings import DURATION_SECONDS
from app.core.errors import ConfigError
from app.database.models import (
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    LiquidityEstimate,
    MarketCandle,
    MarketRegime,
    MarketTransaction,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)
from app.database.models.btbs import ResearchDataset

VERSION = "m12-dataset-v1"
LIQUIDITY = "analytics_liquidity"
DEFAULT_FEATURES = (
    "blocks",
    "subnet_lifecycles",
    "subnet_pool_snapshots",
    "market_candles",
    "capital_flows",
    "market_transactions",
    "liquidity_estimates",
)
_ALLOWED = frozenset(DEFAULT_FEATURES) | {"market_regimes"}
_CEILING = (CANDLES, FLOWS, TRADES, LIQUIDITY)


@dataclass(frozen=True)
class Request:
    from_block: int
    to_block: int
    features: tuple[str, ...] = DEFAULT_FEATURES


def build(session: Session, request: Request, built_at: datetime) -> ResearchDataset:
    """Read stored rows through the analytics checkpoints. A later block is rejected."""
    unknown = sorted(set(request.features) - _ALLOWED)
    if unknown:
        raise ConfigError("unknown feature")
    if not request.features:
        raise ConfigError("features")
    features = tuple(sorted(set(request.features)))
    if type(request.from_block) is not int or type(request.to_block) is not int:
        raise ConfigError("range")
    if request.from_block > request.to_block:
        return _reject(session, request, features, built_at, "reversed_range", None)
    ceiling, checkpoints = _ceiling(session)
    if ceiling is None:
        return _reject(session, request, features, built_at, "no_checkpoint", None)
    if request.to_block > ceiling:
        return _reject(session, request, features, built_at, "beyond_checkpoint", ceiling)
    if "market_regimes" in features and _regime_rows(session, request) == 0:
        return _reject(session, request, features, built_at, "regimes_absent", ceiling)
    coverage, start, end = _coverage(session, request, features, checkpoints, ceiling)
    if coverage["blocks"]["gap"] != 0:
        return _reject(session, request, features, built_at, "range_not_stored", ceiling)
    from app.collectors.continuity import inspect_blocks

    linked = [
        (int(number), str(block_hash), parent_hash)
        for number, block_hash, parent_hash in session.execute(
            select(Block.block_number, Block.block_hash, Block.parent_hash)
            .where(Block.block_number.between(request.from_block, request.to_block))
            .order_by(Block.block_number)
        )
    ]
    if inspect_blocks(linked).breaks:
        return _reject(session, request, features, built_at, "broken_ancestry", ceiling)
    if coverage["blocks"]["unsupported_spec"] != 0:
        return _reject(session, request, features, built_at, "unsupported_spec", ceiling)
    payload = {
        "version": VERSION,
        "status": "accepted",
        "from_block": request.from_block,
        "to_block": request.to_block,
        "features": list(features),
        "source_start": None if start is None else start.isoformat(),
        "source_end": None if end is None else end.isoformat(),
        "coverage": coverage,
    }
    return _store(
        session,
        version=VERSION,
        status="accepted",
        request=request,
        features=features,
        checkpoint_block=ceiling,
        source_start=start,
        source_end=end,
        coverage=coverage,
        checksum=_digest(payload),
        rejection=None,
        built_at=built_at,
    )


def _ceiling(session: Session) -> tuple[int | None, dict[str, int]]:
    found: dict[str, int] = {}
    for stream in _CEILING:
        row = session.get(CollectionCheckpoint, stream)
        if row is None or row.last_block is None:
            return None, found
        found[stream] = row.last_block
    return min(found.values()), found


def _regime_rows(session: Session, request: Request) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(MarketRegime)
            .where(MarketRegime.as_of_block.between(request.from_block, request.to_block))
        )
        or 0
    )


def _coverage(
    session: Session,
    request: Request,
    features: tuple[str, ...],
    checkpoints: dict[str, int],
    ceiling: int,
) -> tuple[dict, datetime | None, datetime | None]:
    count = int(
        session.scalar(
            select(func.count()).select_from(Block).where(Block.block_number.between(request.from_block, request.to_block))
        )
        or 0
    )
    expected = request.to_block - request.from_block + 1
    start = session.scalar(select(Block.block_time).where(Block.block_number == request.from_block))
    end = session.scalar(select(Block.block_time).where(Block.block_number == request.to_block))
    first_hash = session.scalar(select(Block.block_hash).where(Block.block_number == request.from_block))
    last_hash = session.scalar(select(Block.block_hash).where(Block.block_number == request.to_block))
    unsupported = int(
        session.scalar(
            select(func.count())
            .select_from(Block)
            .where(
                Block.block_number.between(request.from_block, request.to_block),
                Block.spec_version.is_(None) | Block.spec_version.not_in(tuple(supported_versions())),
            )
        )
        or 0
    )
    specs = _specs(session, request)
    coverage: dict = {
        "checkpoints": checkpoints,
        "ceiling": ceiling,
        "blocks": {
            "count": count,
            "gap": expected - count,
            "first_hash": first_hash,
            "last_hash": last_hash,
            "unsupported_spec": unsupported,
        },
        "specs": specs,
        "regimes": {"rows": _regime_rows(session, request)},
    }
    if start is not None and end is not None and "market_candles" in features:
        coverage["candles"] = _candles(session, start, end)
    if start is not None and end is not None and "capital_flows" in features:
        coverage["flows"] = _flows(session, start, end)
    if "subnet_pool_snapshots" in features:
        coverage["pools"] = _pools(session, request)
    if "subnet_lifecycles" in features:
        coverage["lifecycles"] = _lifecycles(session, request)
    if "market_transactions" in features:
        coverage["transactions"] = {
            "rows": int(
                session.scalar(
                    select(func.count())
                    .select_from(MarketTransaction)
                    .where(MarketTransaction.block_number.between(request.from_block, request.to_block))
                )
                or 0
            )
        }
    if "liquidity_estimates" in features:
        coverage["quotes"] = _quotes(session, request)
    return coverage, start, end


def _specs(session: Session, request: Request) -> dict[str, int]:
    rows = session.scalars(
        select(Block.spec_version).where(Block.block_number.between(request.from_block, request.to_block))
    )
    counts: dict[str, int] = {}
    for spec in rows:
        key = "null" if spec is None else str(spec)
        counts[key] = counts.get(key, 0) + 1
    return counts


def _candles(session: Session, start: datetime, end: datetime) -> dict:
    result = {}
    for interval, seconds in sorted(DURATION_SECONDS.items()):
        bar = timedelta(seconds=seconds)
        closed = (
            MarketCandle.candle_basis == "spot_state",
            MarketCandle.interval == interval,
            MarketCandle.bucket_start >= start,
            MarketCandle.bucket_start + bar <= end,
        )
        rows = int(session.scalar(select(func.count()).select_from(MarketCandle).where(*closed)) or 0)
        buckets = int(
            session.scalar(select(func.count(func.distinct(MarketCandle.bucket_start))).select_from(MarketCandle).where(*closed))
            or 0
        )
        null_close = int(
            session.scalar(
                select(func.count()).select_from(MarketCandle).where(*closed, MarketCandle.close_price_rao.is_(None))
            )
            or 0
        )
        first = session.scalar(select(func.min(MarketCandle.bucket_start)).where(*closed))
        last = session.scalar(select(func.max(MarketCandle.bucket_start)).where(*closed))
        excluded = int(
            session.scalar(
                select(func.count())
                .select_from(MarketCandle)
                .where(
                    MarketCandle.candle_basis == "spot_state",
                    MarketCandle.interval == interval,
                    MarketCandle.bucket_start >= start,
                    MarketCandle.bucket_start < end,
                    MarketCandle.bucket_start + bar > end,
                )
            )
            or 0
        )
        result[interval] = {
            "rows": rows,
            "buckets": buckets,
            "null_close": null_close,
            "min_bucket": None if first is None else first.isoformat(),
            "max_bucket": None if last is None else last.isoformat(),
            "open_buckets_excluded": excluded,
        }
    return result


def _flows(session: Session, start: datetime, end: datetime) -> dict:
    result = {}
    for interval, seconds in sorted(DURATION_SECONDS.items()):
        bar = timedelta(seconds=seconds)
        closed = (
            CapitalFlow.interval == interval,
            CapitalFlow.bucket_start >= start,
            CapitalFlow.bucket_start + bar <= end,
        )
        rows = int(session.scalar(select(func.count()).select_from(CapitalFlow).where(*closed)) or 0)
        null_net = int(
            session.scalar(
                select(func.count()).select_from(CapitalFlow).where(*closed, CapitalFlow.user_net_tao_rao.is_(None))
            )
            or 0
        )
        result[interval] = {"rows": rows, "null_net": null_net}
    return result


def _pools(session: Session, request: Request) -> dict[str, int]:
    bounds = SubnetPoolSnapshot.block_number.between(request.from_block, request.to_block)
    return {
        "rows": int(session.scalar(select(func.count()).select_from(SubnetPoolSnapshot).where(bounds)) or 0),
        "null_spot": int(
            session.scalar(
                select(func.count()).select_from(SubnetPoolSnapshot).where(bounds, SubnetPoolSnapshot.spot_price_rao.is_(None))
            )
            or 0
        ),
        "null_fee": int(
            session.scalar(
                select(func.count()).select_from(SubnetPoolSnapshot).where(bounds, SubnetPoolSnapshot.fee_rate.is_(None))
            )
            or 0
        ),
    }


def _lifecycles(session: Session, request: Request) -> dict[str, int]:
    eligible = (
        SubnetLifecycle.registered_at_block <= request.to_block,
        (SubnetLifecycle.ended_block.is_(None)) | (SubnetLifecycle.ended_block >= request.from_block),
    )
    rows = list(session.scalars(select(SubnetLifecycle).where(*eligible)))
    return {
        "eligible": len(rows),
        "open_alpha_amm": sum(1 for row in rows if row.ended_block is None and row.market_kind == "alpha_amm"),
        "ended": sum(1 for row in rows if row.ended_block is not None),
        "registered_at": _digest(
            [
                {
                    "id": row.id,
                    "netuid": row.netuid,
                    "registered_at_block": row.registered_at_block,
                    "ended_block": row.ended_block,
                    "market_kind": row.market_kind,
                }
                for row in sorted(rows, key=lambda row: row.id)
            ]
        ),
    }


def _quotes(session: Session, request: Request) -> dict[str, int | None]:
    bounds = (
        LiquidityEstimate.block_number.between(request.from_block, request.to_block),
        LiquidityEstimate.model_version == QUOTE_MODEL,
    )
    return {
        "rows": int(session.scalar(select(func.count()).select_from(LiquidityEstimate).where(*bounds)) or 0),
        "min_block": session.scalar(select(func.min(LiquidityEstimate.block_number)).where(*bounds)),
        "max_block": session.scalar(select(func.max(LiquidityEstimate.block_number)).where(*bounds)),
    }


def _reject(
    session: Session,
    request: Request,
    features: tuple[str, ...],
    built_at: datetime,
    reason: str,
    ceiling: int | None,
) -> ResearchDataset:
    payload = {
        "version": VERSION,
        "status": "rejected",
        "from_block": request.from_block,
        "to_block": request.to_block,
        "features": list(features),
        "rejection": reason,
        "checkpoint_block": ceiling,
    }
    return _store(
        session,
        version=VERSION,
        status="rejected",
        request=request,
        features=features,
        checkpoint_block=ceiling,
        source_start=None,
        source_end=None,
        coverage={"checkpoints": {}, "ceiling": ceiling},
        checksum=_digest(payload),
        rejection=reason,
        built_at=built_at,
    )


def _store(session: Session, **fields) -> ResearchDataset:
    checksum = fields["checksum"]
    existing = session.scalar(select(ResearchDataset).where(ResearchDataset.checksum == checksum))
    if existing is not None:
        return existing
    row = ResearchDataset(
        version=fields["version"],
        status=fields["status"],
        from_block=fields["request"].from_block,
        to_block=fields["request"].to_block,
        checkpoint_block=fields["checkpoint_block"],
        source_start=fields["source_start"],
        source_end=fields["source_end"],
        features=list(fields["features"]),
        coverage=fields["coverage"],
        checksum=checksum,
        rejection=fields["rejection"],
        built_at=fields["built_at"],
        execution_enabled=False,
    )
    session.add(row)
    session.flush()
    return row


def _digest(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()
