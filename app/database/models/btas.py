"""BTAS research tables. Facts stay in the BTIS tables."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import RAO, RATIO, Base, nonnegative

WINDOWS = "('5m', '15m', '1h', '4h', '24h', '7d', '30d')"
WINDOW_CHECK = f'"window" IN {WINDOWS}'
REGIME_LABELS = "('bullish', 'bearish', 'sideways', 'high_volatility', 'uncertain')"


class MarketOverview(Base):
    __tablename__ = "market_overviews"
    __table_args__ = (
        CheckConstraint(WINDOW_CHECK, name="window_known"),
        nonnegative("executed_volume_tao_rao"),
        nonnegative("liquidity_tao_rao"),
    )

    window: Mapped[str] = mapped_column(Text, primary_key=True)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    as_of_block: Mapped[int] = mapped_column(BigInteger)
    coverage_start_block: Mapped[int | None] = mapped_column(BigInteger)
    coverage_end_block: Mapped[int | None] = mapped_column(BigInteger)
    observed: Mapped[bool] = mapped_column(Boolean)
    tao_usd_return: Mapped[Decimal | None] = mapped_column(RATIO)
    advancing_count: Mapped[int | None] = mapped_column(Integer)
    declining_count: Mapped[int | None] = mapped_column(Integer)
    executed_volume_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    net_flow_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    liquidity_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    concentration: Mapped[Decimal | None] = mapped_column(RATIO)
    model_version: Mapped[str] = mapped_column(Text)


class SubnetAnalysisSnapshot(Base):
    __tablename__ = "subnet_analysis_snapshots"
    __table_args__ = (
        nonnegative("tao_reserve_rao"),
        nonnegative("alpha_reserve_rao"),
        nonnegative("executed_volume_tao_rao"),
    )

    lifecycle_id: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"), primary_key=True
    )
    as_of_block: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    netuid: Mapped[int] = mapped_column(Integer)
    market_kind: Mapped[str] = mapped_column(Text)
    spot_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    tao_usd: Mapped[Decimal | None] = mapped_column(RATIO)
    tao_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_reserve_rao: Mapped[Decimal | None] = mapped_column(RAO)
    executed_volume_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    drawdown: Mapped[Decimal | None] = mapped_column(RATIO)
    age_blocks: Mapped[int | None] = mapped_column(BigInteger)
    fundamental_source: Mapped[str | None] = mapped_column(Text)
    fundamental_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_version: Mapped[str] = mapped_column(Text)


class LiquidityEstimate(Base):
    __tablename__ = "liquidity_estimates"
    __table_args__ = (
        CheckConstraint(
            "direction IN ('tao_to_alpha', 'alpha_to_tao')",
            name="direction_known",
        ),
        nonnegative("size_rao"),
        nonnegative("output_rao"),
        nonnegative("fee_rao"),
        nonnegative("slippage_rao"),
    )

    lifecycle_id: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"), primary_key=True
    )
    block_number: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    direction: Mapped[str] = mapped_column(Text, primary_key=True)
    size_rao: Mapped[Decimal] = mapped_column(RAO, primary_key=True)
    model_version: Mapped[str] = mapped_column(Text, primary_key=True)
    output_rao: Mapped[Decimal | None] = mapped_column(RAO)
    fee_rao: Mapped[Decimal | None] = mapped_column(RAO)
    slippage_rao: Mapped[Decimal | None] = mapped_column(RAO)
    price_impact: Mapped[Decimal | None] = mapped_column(RATIO)
    round_trip_cost: Mapped[Decimal | None] = mapped_column(RATIO)
    quoted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stale: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class SubnetCorrelation(Base):
    __tablename__ = "subnet_correlations"
    __table_args__ = (
        CheckConstraint("lifecycle_a < lifecycle_b", name="pair_ordered"),
        CheckConstraint("method IN ('pearson', 'spearman')", name="method_known"),
        CheckConstraint("basis IN ('alpha_tao', 'alpha_usd')", name="basis_known"),
        CheckConstraint(WINDOW_CHECK, name="window_known"),
        nonnegative("observations"),
    )

    lifecycle_a: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"), primary_key=True
    )
    lifecycle_b: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"), primary_key=True
    )
    basis: Mapped[str] = mapped_column(Text, primary_key=True)
    window: Mapped[str] = mapped_column(Text, primary_key=True)
    as_of_block: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    method: Mapped[str] = mapped_column(Text, primary_key=True)
    observations: Mapped[int | None] = mapped_column(Integer)
    coefficient: Mapped[Decimal | None] = mapped_column(RATIO)
    model_version: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict | None] = mapped_column(JSONB)


class MarketRegime(Base):
    """Subnet rows and global rows use separate unique indexes.

    A primary key cannot include the nullable lifecycle of a global row.
    """

    __tablename__ = "market_regimes"
    __table_args__ = (
        CheckConstraint("scope IN ('global', 'subnet')", name="scope_known"),
        CheckConstraint(f"label IN {REGIME_LABELS}", name="label_known"),
        CheckConstraint(
            "(scope = 'global' AND lifecycle_id IS NULL) OR "
            "(scope = 'subnet' AND lifecycle_id IS NOT NULL)",
            name="scope_subject",
        ),
        Index(
            "uq_market_regimes_subnet",
            "scope",
            "lifecycle_id",
            "as_of_block",
            "model_version",
            unique=True,
            postgresql_where=text("lifecycle_id IS NOT NULL"),
        ),
        Index(
            "uq_market_regimes_global",
            "scope",
            "as_of_block",
            "model_version",
            unique=True,
            postgresql_where=text("lifecycle_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    scope: Mapped[str] = mapped_column(Text)
    lifecycle_id: Mapped[int | None] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT")
    )
    as_of_block: Mapped[int] = mapped_column(BigInteger)
    model_version: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    volatility_label: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[dict | None] = mapped_column(JSONB)


class OpportunityScore(Base):
    __tablename__ = "opportunity_scores"
    __table_args__ = (
        CheckConstraint(
            "(score IS NULL AND excluded_reason IS NOT NULL) OR "
            "(score IS NOT NULL AND excluded_reason IS NULL AND score >= 0 AND score <= 100)",
            name="score_or_exclusion",
        ),
    )

    lifecycle_id: Mapped[int] = mapped_column(
        ForeignKey("subnet_lifecycles.id", ondelete="RESTRICT"), primary_key=True
    )
    as_of_block: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    score_version: Mapped[str] = mapped_column(Text, primary_key=True)
    score: Mapped[Decimal | None] = mapped_column(RATIO)
    excluded_reason: Mapped[str | None] = mapped_column(Text)
    rank: Mapped[int | None] = mapped_column(Integer)
    coverage: Mapped[dict | None] = mapped_column(JSONB)


class ScoreComponent(Base):
    __tablename__ = "score_components"
    __table_args__ = (
        CheckConstraint(
            "factor_score IS NULL OR (factor_score >= 0 AND factor_score <= 100)",
            name="factor_score_scale",
        ),
        CheckConstraint(
            "factor_score IS NOT NULL OR contribution IS NULL",
            name="null_factor_has_null_contribution",
        ),
        nonnegative("weight_pct"),
        ForeignKeyConstraint(
            ["lifecycle_id", "as_of_block", "score_version"],
            [
                "opportunity_scores.lifecycle_id",
                "opportunity_scores.as_of_block",
                "opportunity_scores.score_version",
            ],
            ondelete="RESTRICT",
            name="fk_score_components_score",
        ),
    )

    lifecycle_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    as_of_block: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    score_version: Mapped[str] = mapped_column(Text, primary_key=True)
    factor: Mapped[str] = mapped_column(Text, primary_key=True)
    weight_pct: Mapped[Decimal] = mapped_column(RATIO)
    factor_score: Mapped[Decimal | None] = mapped_column(RATIO)
    contribution: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[dict | None] = mapped_column(JSONB)


class RotationMeasurement(Base):
    """Block-pinned rotation inputs. A missing cost stays NULL. Rows are not updated."""

    __tablename__ = "rotation_measurements"
    __table_args__ = (
        nonnegative("entry_cost_rao"),
        nonnegative("exit_cost_rao"),
        nonnegative("advantage_rao"),
        nonnegative("risk_penalty"),
        ForeignKeyConstraint(
            ["lifecycle_id"],
            ["subnet_lifecycles.id"],
            ondelete="RESTRICT",
            name="fk_rotation_measurements_lifecycle",
        ),
    )

    lifecycle_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    as_of_block: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    model_version: Mapped[str] = mapped_column(Text, primary_key=True)
    entry_cost_rao: Mapped[Decimal | None] = mapped_column(RAO)
    exit_cost_rao: Mapped[Decimal | None] = mapped_column(RAO)
    advantage_rao: Mapped[Decimal | None] = mapped_column(RAO)
    risk_penalty: Mapped[Decimal | None] = mapped_column(RATIO)


class AnalysisAlert(Base):
    __tablename__ = "analysis_alerts"

    alert_key: Mapped[str] = mapped_column(Text, primary_key=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    as_of_block: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[dict | None] = mapped_column(JSONB)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AlertDelivery(Base):
    """One outbound attempt for an alert. A sent row is not sent again."""

    __tablename__ = "alert_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed')",
            name="alert_delivery_status",
        ),
        CheckConstraint("attempt_count >= 0", name="alert_delivery_attempts"),
        ForeignKeyConstraint(
            ["alert_key", "opened_at"],
            ["analysis_alerts.alert_key", "analysis_alerts.opened_at"],
            ondelete="RESTRICT",
            name="fk_alert_deliveries_alert",
        ),
    )

    alert_key: Mapped[str] = mapped_column(Text, primary_key=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    destination: Mapped[str] = mapped_column(Text, primary_key=True)
    status: Mapped[str] = mapped_column(Text)
    attempt_count: Mapped[int] = mapped_column(Integer)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
