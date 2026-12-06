"""Point-in-time strategy contracts. Evaluation receives these values and does not load them."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

Action = Literal["BUY", "HOLD", "REDUCE", "SELL", "NO_SIGNAL", "BLOCKED"]
Quality = Literal["complete", "incomplete", "withheld"]
ValidationStatus = Literal["UNVALIDATED"]
SignalState = Literal["CREATED", "ACTIVE", "EXPIRED", "INVALIDATED", "SUPERSEDED"]
Direction = Literal["tao_to_alpha", "alpha_to_tao"]


@dataclass(frozen=True)
class SubnetIdentity:
    lifecycle_id: int
    netuid: int
    mechanism: int
    market_kind: str
    registered_at_block: int
    ended_block: int | None
    network: str
    spec_version: int
    block_number: int
    block_hash: str | None
    event_time: datetime
    available_at: datetime | None
    observed_at: datetime | None
    quality: Quality


@dataclass(frozen=True)
class MarketSnapshot:
    lifecycle_id: int
    block_number: int
    block_hash: str | None
    event_time: datetime
    available_at: datetime | None
    observed_at: datetime | None
    source_id: str
    tao_reserve_rao: int | None
    alpha_reserve_rao: int | None
    spot_price_rao: int | None
    fee_rate: int | None
    quality: Quality


@dataclass(frozen=True)
class FeatureSnapshot:
    lifecycle_id: int
    name: str
    value: Decimal | None
    as_of_block: int
    feature_version: str
    available_at: datetime | None
    observed_at: datetime | None
    source_id: str
    quality: Quality


@dataclass(frozen=True)
class QuoteEstimate:
    lifecycle_id: int
    block_number: int
    direction: Direction
    size_rao: int
    output_rao: int | None
    fee_rao: int | None
    slippage_rao: int | None
    price_impact: Decimal | None
    model_version: str
    quoted_at: datetime | None
    quality: Quality


@dataclass(frozen=True)
class FlowTrade:
    """One classified stake event. Transfers, failures, and duplicates are not trade flow."""

    kind: str
    tao_net_rao: int | None = None
    tao_gross_rao: int | None = None
    event_index: int = 0


@dataclass(frozen=True)
class FlowWindow:
    """Observed trade flow for one finished interval. The reserve is the opening reserve."""

    interval: str
    net_rao: int | None
    opening_reserve_rao: int | None
    reserve_delta_rao: int | None
    previous_net_rao: int | None
    trades: tuple[FlowTrade, ...] = ()


@dataclass(frozen=True)
class WhaleTrade:
    """One public event. A repeated event index is the same economic operation."""

    kind: str
    coldkey: str
    event_index: int
    tao_net_rao: int | None = None
    tao_gross_rao: int | None = None
    failed: bool = False


@dataclass(frozen=True)
class CandleBar:
    """One finished candle. Spot and execution bars are not mixed."""

    source: str
    high_rao: int | None
    low_rao: int | None
    close_rao: int | None
    volume_rao: int | None
    stale: bool = False
    block_number: int | None = None


@dataclass(frozen=True)
class RotationCandidate:
    """One lifecycle in a rotation universe. Missing ratios stay None."""

    lifecycle_id: int
    netuid: int
    market_kind: str
    ended_block: int | None
    reused: bool
    inferred: bool
    relative_strength: Decimal | None
    flow_ratio: Decimal | None
    volume_rao: int | None
    entry_cost_rao: int | None
    exit_cost_rao: int | None
    advantage_rao: int | None
    risk_penalty: Decimal | None


@dataclass(frozen=True)
class PriceLeg:
    """One subnet's prices. Timestamps must match the other leg. A short is not assumed."""

    lifecycle_id: int
    prices_rao: tuple[int | None, ...]
    timestamps: tuple[datetime, ...]
    short_available: bool


@dataclass(frozen=True)
class RegimeObservation:
    """One supplied regime label. This is not a price classification."""

    block_number: int
    label: str
    confidence: Decimal | None
    quality: Quality
    evidence_reason: str | None = None
    trend_t: Decimal | None = None
    volatility_label: str | None = None


@dataclass(frozen=True)
class FusionFactor:
    """One already-scaled fusion input. A missing value stays None."""

    name: str
    value: Decimal | None


@dataclass(frozen=True)
class PortfolioSnapshot:
    """Read-only or synthetic holdings. An unknown book is not an empty book."""

    synthetic: bool
    observed: bool
    alpha_rao_by_lifecycle: dict[int, int] | None


@dataclass(frozen=True)
class StrategyContext:
    identity: SubnetIdentity
    market: MarketSnapshot
    features: tuple[FeatureSnapshot, ...]
    quotes: tuple[QuoteEstimate, ...]
    portfolio: PortfolioSnapshot
    as_of_block: int
    as_of: datetime
    config_hash: str
    input_version: str
    history_bars: int | None = None
    finalized: bool = True
    fresh: bool = True
    max_price_impact: Decimal | None = None
    closes_rao: tuple[int | None, ...] = ()
    volumes_rao: tuple[int | None, ...] = ()
    net_flow_rao: int | None = None
    regime: str | None = None
    flow_windows: tuple[FlowWindow, ...] = ()
    whale_trades: tuple[WhaleTrade, ...] = ()
    opening_reserve_rao: int | None = None
    candles: tuple[CandleBar, ...] = ()
    rotation_candidates: tuple[RotationCandidate, ...] = ()
    evaluation_interval: str | None = None
    training_a: PriceLeg | None = None
    training_b: PriceLeg | None = None
    eval_a: PriceLeg | None = None
    eval_b: PriceLeg | None = None
    scenario_entry_cost_rao: int | None = None
    scenario_exit_cost_rao: int | None = None
    scenario_advantage_rao: int | None = None
    regime_history: tuple[RegimeObservation, ...] = ()
    target_strategy: str | None = None
    fusion_factors: tuple[FusionFactor, ...] = ()
    liquidity_failed: bool = False
    regime_map_note: str | None = None


@dataclass(frozen=True)
class SignalFactor:
    name: str
    value: Decimal | None
    weight: Decimal | None
    contribution: Decimal | None
    source_id: str


@dataclass(frozen=True)
class StrategyDecision:
    action: Action
    reasons: tuple[str, ...]
    factors: tuple[SignalFactor, ...]
    blocked_reason: str | None


@dataclass(frozen=True)
class Signal:
    signal_id: str
    decision: StrategyDecision
    validation_status: ValidationStatus
    execution_enabled: bool
    state: SignalState


@dataclass(frozen=True)
class SignalOutcome:
    signal_id: str
    horizon: str
    outcome_version: str
    gross_scenario_return: Decimal | None
    net_scenario_return: Decimal | None
    coverage: str
    pending: bool


def decision_id(strategy: str, version: str, context: StrategyContext) -> str:
    """Same strategy, version, and context fields always hash to the same id."""
    payload = {
        "as_of_block": context.as_of_block,
        "config_hash": context.config_hash,
        "input_version": context.input_version,
        "lifecycle_id": context.identity.lifecycle_id,
        "target_strategy": context.target_strategy,
        "strategy": strategy,
        "version": version,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def signal_from(strategy: str, version: str, context: StrategyContext, decision: StrategyDecision) -> Signal:
    return Signal(
        signal_id=decision_id(strategy, version, context),
        decision=decision,
        validation_status="UNVALIDATED",
        execution_enabled=False,
        state="CREATED",
    )


def pending_outcome(signal_id: str, horizon: str, outcome_version: str, coverage: str) -> SignalOutcome:
    """A horizon that has not closed. The returns stay NULL."""
    return SignalOutcome(
        signal_id=signal_id,
        horizon=horizon,
        outcome_version=outcome_version,
        gross_scenario_return=None,
        net_scenario_return=None,
        coverage=coverage,
        pending=True,
    )
