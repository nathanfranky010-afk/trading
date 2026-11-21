"""Evaluate stored lifecycles. No signal and no checkpoint are written without `live_blocks`."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, SubnetLifecycle, SubnetPoolSnapshot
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
from app.strategy.breakout import BreakoutStrategy
from app.strategy.capital_flow import CapitalFlowStrategy
from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, StrategyContext, SubnetIdentity
from app.strategy.fusion import FusionStrategy
from app.strategy.liquidity import LiquidityStrategy
from app.strategy.mean_reversion import MeanReversionStrategy
from app.strategy.ml import MachineLearningStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.regime import RegimeFilter
from app.strategy.registry import CONSUMER, Registry
from app.strategy.relative_value import RelativeValueStrategy
from app.strategy.rotation import RotationStrategy
from app.strategy.whale import WhaleStrategy

INGESTION_STREAM = "live_blocks"
INPUT_VERSION = "btss-publish-v1"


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


def publish(session: Session, registry: Registry, updated_at: datetime | None = None) -> int:
    """Return the number of signals stored. Missing ingestion stores nothing."""
    ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if ingestion is None or ingestion.last_block is None:
        return 0
    moment = updated_at or datetime.now(timezone.utc)
    stored = 0
    for lifecycle in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.market_kind == "alpha_amm")):
        if lifecycle.ended_block is not None or lifecycle.mechanism is None:
            continue
        pool = _latest_pool(session, lifecycle.id, ingestion.last_block)
        block = session.get(Block, ingestion.last_block)
        if pool is None or block is None:
            continue
        for name in sorted(registry._entries):
            entry = registry._entries[name]
            config_hash = entry.strategy.validate_config({})
            context = pool_context(lifecycle, block, pool, config_hash)
            try:
                signal = registry.evaluate_one(name, {}, context)
            except Exception:
                continue
            if signal is None:
                continue
            if _store_signal(session, entry.strategy.name, entry.strategy.version, config_hash, signal, context, moment):
                stored += 1
    if stored:
        _mark(session, ingestion.last_block, moment)
    session.flush()
    held = session.get(CollectionCheckpoint, INGESTION_STREAM)
    if held is None or held.last_block != ingestion.last_block:
        raise RuntimeError("strategy publish changed the ingestion checkpoint")
    return stored


def _mark(session: Session, block: int, updated_at: datetime) -> None:
    row = session.get(StrategyCheckpoint, CONSUMER)
    if row is None:
        session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=block, updated_at=updated_at))
        return
    row.watermark_block = block
    row.updated_at = updated_at


def _latest_pool(session: Session, lifecycle_id: int, as_of_block: int) -> SubnetPoolSnapshot | None:
    rows = session.scalars(
        select(SubnetPoolSnapshot)
        .where(SubnetPoolSnapshot.lifecycle_id == lifecycle_id, SubnetPoolSnapshot.block_number <= as_of_block)
        .order_by(SubnetPoolSnapshot.block_number.desc())
    )
    return rows.first()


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


def _store_signal(session, name, version, config_hash, signal, context, moment) -> bool:
    if session.get(StrategySignal, signal.signal_id) is not None:
        return False
    row = session.get(Strategy, name)
    if row is None:
        row = Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED")
        session.add(row)
        session.flush()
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
            input_version=INPUT_VERSION,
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
