"""One read-only warehouse snapshot, taken now rather than backdated to a historical block."""

from collections import defaultdict
from time import monotonic, sleep

from sqlalchemy import create_engine, exists, func, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.capital_flows.compute import ClassifiedStake
from app.analytics.liquidity import MODEL_VERSION
from app.analytics.pipeline import INGESTION, STAKE_EVENTS, TRADES
from app.analytics.quant_archive import Capture, Frame, Successor
from app.database.models import (
    Block, BlockchainEvent, CollectionCheckpoint, LiquidityEstimate, MarketTransaction, SubnetLifecycle, SubnetPoolSnapshot,
)
from app.database.models.base import whole_rao as _rao
from app.database.research_guard import assert_migration_database
from app.strategy.contracts import MarketSnapshot, QuoteEstimate


def _trades(session, start, end, headers):
    checkpoint = session.get(CollectionCheckpoint, TRADES)
    if (len(headers) != end - start + 1 or checkpoint is None
            or checkpoint.last_block != end or checkpoint.last_hash != headers[-1].block_hash):
        return None
    for left, right in zip(headers, headers[1:]):
        if right.parent_hash != left.block_hash:
            return None
    counts = dict(session.execute(select(BlockchainEvent.block_number, func.count()).where(
        BlockchainEvent.block_number.between(start, end)).group_by(BlockchainEvent.block_number)).all())
    if any(h.event_count != counts.get(h.block_number, 0) for h in headers):
        return None
    unclassified = exists().where(
        BlockchainEvent.block_number.between(start, end), BlockchainEvent.module == "SubtensorModule",
        BlockchainEvent.event_name.in_(STAKE_EVENTS),
        ~exists().where(MarketTransaction.block_number == BlockchainEvent.block_number,
                        MarketTransaction.event_index == BlockchainEvent.event_index).correlate(BlockchainEvent),
    )
    if session.scalar(select(unclassified)):
        return None
    times = {h.block_number: h.block_time for h in headers}
    grouped = defaultdict(list)
    for t in session.scalars(select(MarketTransaction).where(
        MarketTransaction.block_number.between(start, end), MarketTransaction.tx_type.in_(("alpha_buy", "alpha_sell")),
    ).order_by(MarketTransaction.block_number, MarketTransaction.event_index)):
        amount, fee = _rao(t.tao_rao), _rao(t.fee_rao)
        net = None
        if t.tx_type == "alpha_buy" and t.fee_asset == "TAO" and amount is not None and fee is not None and fee <= amount:
            net = amount - fee
        grouped[t.lifecycle_id].append(ClassifiedStake(t.tx_type, t.lifecycle_id, t.coldkey or "", t.block_number,
            t.event_index, times[t.block_number], net, _rao(t.tao_gross_rao), _rao(t.alpha_gross_rao)))
    return grouped


def capture_tip(session: Session, network: str, stride: int) -> Frame:
    """Caller supplies a read-only repeatable snapshot; no data from the successor enters this result."""
    if stride < 1:
        raise ValueError("scan stride must be positive")
    checkpoint = session.get(CollectionCheckpoint, INGESTION)
    if checkpoint is None or checkpoint.last_block is None:
        raise ValueError("missing live-block checkpoint")
    end = checkpoint.last_block
    start = end - stride + 1
    headers = session.scalars(select(Block).where(Block.block_number.between(start, end)).order_by(Block.block_number)).all()
    if not headers or headers[-1].block_number != end:
        raise ValueError("checkpoint header missing")
    head = headers[-1]
    if head.source != "live" or head.block_hash != checkpoint.last_hash:
        raise ValueError("checkpoint is not a matching live header")
    pools = session.execute(select(SubnetLifecycle, SubnetPoolSnapshot).outerjoin(SubnetPoolSnapshot,
        (SubnetPoolSnapshot.lifecycle_id == SubnetLifecycle.id) & (SubnetPoolSnapshot.block_number == end)).where(
        SubnetLifecycle.market_kind == "alpha_amm", SubnetLifecycle.netuid > 0, SubnetLifecycle.first_seen_block <= end,
        SubnetLifecycle.registered_at_block <= end, or_(SubnetLifecycle.ended_block.is_(None), SubnetLifecycle.ended_block > end),
    ).order_by(SubnetLifecycle.id)).all()
    trades = _trades(session, start, end, headers)
    quotes = defaultdict(list)
    for q in session.scalars(select(LiquidityEstimate).where(
        LiquidityEstimate.block_number == end, LiquidityEstimate.model_version == MODEL_VERSION,
        LiquidityEstimate.stale.is_(False)).order_by(LiquidityEstimate.lifecycle_id, LiquidityEstimate.direction, LiquidityEstimate.size_rao)):
        size = _rao(q.size_rao)
        if not size or (q.price_impact is not None and (not q.price_impact.is_finite() or q.price_impact < 0)):
            continue
        quotes[q.lifecycle_id].append(QuoteEstimate(q.lifecycle_id, end, q.direction, size, _rao(q.output_rao),
            _rao(q.fee_rao), _rao(q.slippage_rao), q.price_impact, q.model_version, q.quoted_at, "complete"))
    # Read the actual database wall clock AFTER all source reads, not the chain's event time.
    observed = session.scalar(select(func.clock_timestamp()))
    if observed < head.block_time:
        raise ValueError("warehouse clock precedes the source header")
    captures = []
    for life, pool in pools:
        market = MarketSnapshot(life.id, end, head.block_hash, head.block_time, observed, observed,
            f"btis.subnet_pool_snapshots:{end}:{life.id}", _rao(pool.tao_reserve_rao) if pool else None,
            _rao(pool.alpha_reserve_rao) if pool else None, _rao(pool.spot_price_rao) if pool else None,
            pool.fee_rate if pool else None, "complete")
        spans_window = max(life.first_seen_block, life.registered_at_block) <= start
        scan = tuple(trades[life.id]) if trades is not None and spans_window else None
        captures.append(Capture(market=market, netuid=life.netuid, available_block=end, trades=scan,
            tao_in_emission_rao=_rao(pool.tao_in_emission_rao) if pool else None, quotes=tuple(quotes[life.id])))
    members = tuple(c.market.lifecycle_id for c in captures)
    complete = trades is not None and not (trades.keys() - set(members)) and all(c.trades is not None for c in captures)
    return Frame(network=network, stride_blocks=stride, block=end, block_hash=head.block_hash,
                 decision_at=observed, captures=tuple(captures), trade_universe=members if complete else None,
                 runtime_spec_version=head.spec_version)


def _read_only(session):
    session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
    assert_migration_database(session.scalar(select(func.current_database())))


def export_tip(url: str, network: str, stride: int) -> Frame:
    """Only emit evidence if the captured data existed before the next canonical block."""
    assert_migration_database(make_url(url).database)
    engine = create_engine(url, isolation_level="REPEATABLE READ", poolclass=NullPool)
    try:
        with Session(engine) as session:
            _read_only(session)
            frame = capture_tip(session, network, stride)
        deadline = monotonic() + 30
        while True:
            # A new read snapshot sees only the successor's identity and clock; never its market data.
            with Session(engine) as session:
                _read_only(session)
                row = session.execute(select(Block.block_number, Block.block_hash, Block.parent_hash, Block.block_time)
                    .where(Block.block_number == frame.block + 1)).one_or_none()
                if row is not None:
                    proof = Successor(block=row.block_number, block_hash=row.block_hash, parent_hash=row.parent_hash,
                                      block_time=row.block_time)
                    return Frame(**{**dict(frame), "successor": proof})
            if monotonic() >= deadline:
                raise ValueError("no successor header to verify availability; capture was not exported")
            sleep(0.5)
    finally:
        engine.dispose()
