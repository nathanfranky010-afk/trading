"""BTRS decision tables in schema btrs. They do not replace BTIS, BTAS, BTSS, or BTBS rows."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Identity, Integer, MetaData, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.database.models.base import NAMING, RAO, RATIO, nonnegative


class BtrsBase(DeclarativeBase):
    metadata = MetaData(schema="btrs", naming_convention=NAMING)


class RiskPolicy(BtrsBase):
    __tablename__ = "risk_policies"
    __table_args__ = (
        UniqueConstraint("version", name="uq_risk_policies_version"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        nonnegative("max_drawdown_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    version: Mapped[str] = mapped_column(Text)
    capital_policy: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    enforce_reserve: Mapped[bool] = mapped_column(Boolean)
    require_expiry: Mapped[bool] = mapped_column(Boolean)
    require_quote: Mapped[bool] = mapped_column(Boolean)
    require_regime: Mapped[bool] = mapped_column(Boolean)
    require_correlation: Mapped[bool] = mapped_column(Boolean)
    require_volatility: Mapped[bool] = mapped_column(Boolean)
    require_drawdown: Mapped[bool] = mapped_column(Boolean)
    max_spot_age_blocks: Mapped[int] = mapped_column(Integer)
    max_drawdown_rao: Mapped[Decimal | None] = mapped_column(RAO)
    risk_budget: Mapped[Decimal | None] = mapped_column(RATIO)
    stop_distance: Mapped[Decimal | None] = mapped_column(RATIO)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RiskDecision(BtrsBase):
    __tablename__ = "risk_decisions"
    __table_args__ = (
        UniqueConstraint("decision_id", name="uq_risk_decisions_decision_id"),
        CheckConstraint("verdict IN ('APPROVE', 'REDUCE', 'REJECT')", name="verdict_known"),
        CheckConstraint(
            "action IN ('BUY', 'SELL', 'REDUCE', 'HOLD', 'NO_SIGNAL', 'BLOCKED') "
            "AND (action IN ('BUY', 'SELL', 'REDUCE') OR verdict = 'REJECT')",
            name="action_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("verdict = 'REJECT' OR permitted_rao > 0", name="permit_when_accepted"),
        nonnegative("requested_rao"),
        nonnegative("permitted_rao"),
        nonnegative("cash_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    decision_id: Mapped[str] = mapped_column(Text)
    # Revision 0358 adds the FK after the paper schema exists.
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    policy_id: Mapped[int] = mapped_column(ForeignKey("btrs.risk_policies.id", ondelete="RESTRICT"))
    signal_id: Mapped[str | None] = mapped_column(Text)
    lifecycle_id: Mapped[int] = mapped_column(BigInteger)
    netuid: Mapped[int] = mapped_column(Integer)
    block_number: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    reasons: Mapped[list] = mapped_column(JSONB)
    capital_inputs: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    requested_rao: Mapped[Decimal | None] = mapped_column(RAO)
    permitted_rao: Mapped[Decimal | None] = mapped_column(RAO)
    cash_rao: Mapped[Decimal | None] = mapped_column(RAO)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RiskViolation(BtrsBase):
    __tablename__ = "risk_violations"
    __table_args__ = (UniqueConstraint("decision_row_id", "reason", name="uq_risk_violations_reason"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    decision_row_id: Mapped[int] = mapped_column(ForeignKey("btrs.risk_decisions.id", ondelete="RESTRICT"))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
