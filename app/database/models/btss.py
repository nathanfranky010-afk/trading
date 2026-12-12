"""BTSS signal tables in schema btss. They do not replace BTIS or BTAS rows."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.database.models.base import NAMING, RAO, RATIO, nonnegative
from app.database.models.schema import SubnetLifecycle

WINDOWS = "('5m', '15m', '1h', '4h', '24h', '7d', '30d')"


class BtssBase(DeclarativeBase):
    metadata = MetaData(schema="btss", naming_convention=NAMING)


class Strategy(BtssBase):
    __tablename__ = "strategies"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'RESEARCH', 'DISABLED', 'VALIDATED')",
            name="status_known",
        ),
        CheckConstraint(
            "validation_status IN ('UNVALIDATED', 'VALIDATED')",
            name="validation_known",
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    validation_status: Mapped[str] = mapped_column(Text)


class StrategyVersion(BtssBase):
    __tablename__ = "strategy_versions"
    __table_args__ = (
        UniqueConstraint("strategy_id", "version", name="uq_strategy_versions_version"),
        CheckConstraint(
            "origin IS NULL OR origin IN ('HUMAN', 'AI_ASSISTED', 'OPTIMIZER')",
            name="origin_known",
        ),
        CheckConstraint(
            "hypothesis IS NULL OR (length(btrim(hypothesis)) > 0 AND position('://' in hypothesis) = 0)",
            name="hypothesis_plain",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(ForeignKey("btss.strategies.id", ondelete="RESTRICT"))
    version: Mapped[str] = mapped_column(Text)
    code_hash: Mapped[str] = mapped_column(Text)
    config_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hypothesis: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str | None] = mapped_column(Text)
    parent_version_id: Mapped[int | None] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))


class StrategyParameter(BtssBase):
    __tablename__ = "strategy_parameters"
    __table_args__ = (
        UniqueConstraint("version_id", "name", name="uq_strategy_parameters_name"),
        CheckConstraint(
            "value_type IN ('integer', 'decimal', 'text', 'boolean')",
            name="value_type_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)
    value_text: Mapped[str] = mapped_column(Text)
    value_type: Mapped[str] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(Text)


class StrategyCondition(BtssBase):
    __tablename__ = "strategy_conditions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)
    comparison: Mapped[str] = mapped_column(Text)
    threshold_value: Mapped[Decimal | None] = mapped_column(RATIO)
    rationale: Mapped[str] = mapped_column(Text)


class StrategyRun(BtssBase):
    __tablename__ = "strategy_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'completed', 'failed')", name="status_known"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    watermark_block: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)


class StrategySignal(BtssBase):
    __tablename__ = "strategy_signals"
    __table_args__ = (
        Index(
            "uq_strategy_signals_idempotent",
            "version_id",
            "lifecycle_id",
            "as_of_block",
            "input_version",
            text("COALESCE(target_strategy, '')"),
            unique=True,
        ),
        CheckConstraint(
            "action IN ('BUY', 'HOLD', 'REDUCE', 'SELL', 'NO_SIGNAL', 'BLOCKED')",
            name="action_known",
        ),
        CheckConstraint(
            "validation_status IN ('UNVALIDATED', 'VALIDATION_PENDING', 'VALIDATED', 'REJECTED', 'EXPIRED', 'REVOKED')",
            name="validation_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("score_is_probability = false", name="score_not_probability"),
        nonnegative("reference_price_rao"),
        nonnegative("entry_quote_rao"),
    )

    signal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_runs.id", ondelete="RESTRICT"))
    version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    lifecycle_id: Mapped[int] = mapped_column(ForeignKey(SubnetLifecycle.id, ondelete="RESTRICT"))
    netuid: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(Text)
    signal_score: Mapped[Decimal | None] = mapped_column(RATIO)
    score_is_probability: Mapped[bool] = mapped_column(Boolean)
    as_of_block: Mapped[int] = mapped_column(BigInteger)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reference_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    entry_quote_rao: Mapped[Decimal | None] = mapped_column(RAO)
    data_quality: Mapped[str] = mapped_column(Text)
    validation_status: Mapped[str] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    reasons: Mapped[list[str] | None] = mapped_column(JSONB)
    input_version: Mapped[str] = mapped_column(Text)
    target_strategy: Mapped[str | None] = mapped_column(Text)
    regime_map_note: Mapped[str | None] = mapped_column(Text)


class SignalFactor(BtssBase):
    __tablename__ = "signal_factors"
    __table_args__ = (UniqueConstraint("signal_id", "name", name="uq_signal_factors_name"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("btss.strategy_signals.signal_id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal | None] = mapped_column(RATIO)
    weight: Mapped[Decimal | None] = mapped_column(RATIO)
    contribution: Mapped[Decimal | None] = mapped_column(RATIO)
    source_id: Mapped[str] = mapped_column(Text)


class SignalHistory(BtssBase):
    __tablename__ = "signal_history"
    __table_args__ = (
        Index("ix_signal_history_activation", "signal_id", "effective_at", postgresql_where=text("state = 'ACTIVE'")),
        CheckConstraint(
            "state IN ('CREATED', 'ACTIVE', 'EXPIRED', 'INVALIDATED', 'SUPERSEDED')",
            name="state_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("btss.strategy_signals.signal_id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StrategyReview(BtssBase):
    """A human decision on one strategy version. It does not mark the strategy VALIDATED."""

    __tablename__ = "strategy_reviews"
    __table_args__ = (
        CheckConstraint("status IN ('APPROVED', 'REVOKED')", name="status_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("length(btrim(reviewer)) > 0", name="reviewer_present"),
        CheckConstraint("length(btrim(evidence)) > 0 AND position('://' in evidence) = 0", name="evidence_plain"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    reviewer: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    backtest_run_id: Mapped[int | None] = mapped_column(BigInteger)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SignalOutcome(BtssBase):
    __tablename__ = "signal_outcomes"
    __table_args__ = (
        UniqueConstraint("signal_id", "horizon", "outcome_version", name="uq_signal_outcomes_horizon"),
        CheckConstraint(
            "(pending = false) OR (gross_scenario_return IS NULL AND net_scenario_return IS NULL)",
            name="pending_has_null_returns",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("btss.strategy_signals.signal_id", ondelete="RESTRICT"))
    horizon: Mapped[str] = mapped_column(Text)
    outcome_version: Mapped[str] = mapped_column(Text)
    gross_scenario_return: Mapped[Decimal | None] = mapped_column(RATIO)
    net_scenario_return: Mapped[Decimal | None] = mapped_column(RATIO)
    coverage: Mapped[str] = mapped_column(Text)
    pending: Mapped[bool] = mapped_column(Boolean)


class StrategyPerformance(BtssBase):
    __tablename__ = "strategy_performance"
    __table_args__ = (
        CheckConstraint(f'"interval" IN {WINDOWS}', name="interval_known"),
        nonnegative("sample_count"),
    )

    version_id: Mapped[int] = mapped_column(
        ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"), primary_key=True
    )
    interval: Mapped[str] = mapped_column("interval", Text, primary_key=True)
    methodology: Mapped[str] = mapped_column(Text, primary_key=True)
    sample_count: Mapped[int | None] = mapped_column(Integer)
    metrics: Mapped[dict | None] = mapped_column(JSONB)


class StrategyWeight(BtssBase):
    __tablename__ = "strategy_weights"
    __table_args__ = (
        CheckConstraint("weight >= 0 AND weight <= 100", name="weight_scale"),
    )

    version_id: Mapped[int] = mapped_column(
        ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"), primary_key=True
    )
    factor: Mapped[str] = mapped_column(Text, primary_key=True)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    weight: Mapped[Decimal] = mapped_column(RATIO)


class StrategyModel(BtssBase):
    __tablename__ = "strategy_models"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(ForeignKey("btss.strategies.id", ondelete="RESTRICT"))
    family: Mapped[str] = mapped_column(Text)


class StrategyModelVersion(BtssBase):
    __tablename__ = "strategy_model_versions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_models.id", ondelete="RESTRICT"))
    artifact_hash: Mapped[str] = mapped_column(Text)
    feature_schema: Mapped[dict | None] = mapped_column(JSONB)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StrategyExecutionLog(BtssBase):
    __tablename__ = "strategy_execution_logs"
    __table_args__ = (
        CheckConstraint("severity IN ('info', 'warning', 'error')", name="severity_known"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_runs.id", ondelete="RESTRICT"))
    severity: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    context: Mapped[dict | None] = mapped_column(JSONB)


class StrategyCheckpoint(BtssBase):
    __tablename__ = "strategy_checkpoints"

    consumer: Mapped[str] = mapped_column(Text, primary_key=True)
    watermark_block: Mapped[int | None] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StrategySelection(BtssBase):
    """The configuration a research pass reads. Selection is not validation or paper permission."""

    __tablename__ = "strategy_selections"

    strategy_id: Mapped[str] = mapped_column(ForeignKey("btss.strategies.id", ondelete="RESTRICT"), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    selected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OptimizationExperiment(BtssBase):
    """A bounded search request. A blocked row did not fit a model."""

    __tablename__ = "optimization_experiments"
    __table_args__ = (
        CheckConstraint("method IN ('grid', 'random')", name="method_known"),
        CheckConstraint("status IN ('blocked', 'completed', 'cancelled')", name="status_known"),
        CheckConstraint(
            "objective IS NULL OR (length(btrim(objective)) > 0 AND position('://' in objective) = 0)",
            name="objective_plain",
        ),
        CheckConstraint(
            "search_text IS NULL OR position('://' in search_text) = 0",
            name="search_plain",
        ),
        CheckConstraint("budget > 0", name="budget_positive"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(ForeignKey("btss.strategies.id", ondelete="RESTRICT"))
    parent_version_id: Mapped[int] = mapped_column(ForeignKey("btss.strategy_versions.id", ondelete="RESTRICT"))
    method: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(Integer)
    budget: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)
    objective: Mapped[str | None] = mapped_column(Text)
    search_text: Mapped[str | None] = mapped_column(Text)
    failure: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
