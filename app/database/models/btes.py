"""BTES dry-run rows in schema btes. They do not sign or replace upstream rows."""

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
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.database.models.base import NAMING, RAO, nonnegative

_ORDER_STATES = (
    "CREATED",
    "VALIDATING",
    "VALIDATED",
    "REJECTED",
    "EXPIRED",
    "DRY_RUN_COMPLETE",
    "CANCELLED",
    "FAILED",
)
_EVENT_STATES = _ORDER_STATES + ("HALTED",)


class BtesBase(DeclarativeBase):
    metadata = MetaData(schema="btes", naming_convention=NAMING)


class ExecutionOrder(BtesBase):
    __tablename__ = "execution_orders"
    __table_args__ = (
        CheckConstraint("state IN ('" + "', '".join(_ORDER_STATES) + "')", name="state_known"),
        CheckConstraint("retry IN ('no_retry', 'needs_input')", name="retry_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("intent_id IS NULL OR state <> 'REJECTED'", name="rejection_has_no_intent"),
        Index("uq_execution_orders_intent", "intent_id", unique=True, postgresql_where=text("intent_id IS NOT NULL")),
        nonnegative("permitted_rao"),
    )

    order_key: Mapped[str] = mapped_column(Text, primary_key=True)
    state: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    retry: Mapped[str] = mapped_column(Text)
    intent_id: Mapped[str | None] = mapped_column(Text)
    policy_version: Mapped[str | None] = mapped_column(Text)
    decision_id: Mapped[str | None] = mapped_column(Text)
    signal_id: Mapped[str | None] = mapped_column(Text)
    spec_version: Mapped[int | None] = mapped_column(Integer)
    block_number: Mapped[int | None] = mapped_column(BigInteger)
    action: Mapped[str | None] = mapped_column(Text)
    permitted_rao: Mapped[Decimal | None] = mapped_column(RAO)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class ExecutionEvent(BtesBase):
    __tablename__ = "execution_events"
    __table_args__ = (
        CheckConstraint("state IN ('" + "', '".join(_EVENT_STATES) + "')", name="state_known"),
        CheckConstraint("(state = 'HALTED') = (order_key IS NULL)", name="halt_is_machine"),
        Index(
            "uq_execution_events_one_completion",
            "order_key",
            unique=True,
            postgresql_where=text("state = 'DRY_RUN_COMPLETE'"),
        ),
        Index("uq_execution_events_one_halt", "state", unique=True, postgresql_where=text("state = 'HALTED'")),
    )

    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_key: Mapped[str | None] = mapped_column(ForeignKey("btes.execution_orders.order_key", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    intent_id: Mapped[str | None] = mapped_column(Text)


class ExecutionCall(BtesBase):
    __tablename__ = "execution_calls"
    __table_args__ = (
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("direction IN ('tao_to_alpha', 'alpha_to_tao')", name="direction_known"),
        nonnegative("gross_input_rao"),
        nonnegative("output_rao"),
        nonnegative("slippage_rao"),
        nonnegative("fee_rao"),
        nonnegative("inclusion_fee_rao"),
        nonnegative("limit_price_rao"),
    )

    intent_id: Mapped[str] = mapped_column(Text, primary_key=True)
    order_key: Mapped[str] = mapped_column(ForeignKey("btes.execution_orders.order_key", ondelete="RESTRICT"))
    pallet: Mapped[str] = mapped_column(Text)
    call_name: Mapped[str] = mapped_column(Text)
    call_hash: Mapped[str] = mapped_column(Text)
    spec_version: Mapped[int] = mapped_column(Integer)
    netuid: Mapped[int] = mapped_column(Integer)
    direction: Mapped[str] = mapped_column(Text)
    gross_input_rao: Mapped[Decimal] = mapped_column(RAO)
    output_rao: Mapped[Decimal] = mapped_column(RAO)
    slippage_rao: Mapped[Decimal] = mapped_column(RAO)
    fee_rao: Mapped[Decimal | None] = mapped_column(RAO)
    inclusion_fee_rao: Mapped[Decimal] = mapped_column(RAO)
    limit_price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    allow_partial: Mapped[bool | None] = mapped_column(Boolean)
    complete: Mapped[bool] = mapped_column(Boolean)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class ExecutionAlert(BtesBase):
    __tablename__ = "execution_alerts"
    __table_args__ = (CheckConstraint("execution_enabled = false", name="execution_disabled"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    order_key: Mapped[str | None] = mapped_column(ForeignKey("btes.execution_orders.order_key", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class ExecutionCheckpoint(BtesBase):
    __tablename__ = "execution_checkpoint"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        nonnegative("last_sequence"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    halted: Mapped[bool] = mapped_column(Boolean)
    last_sequence: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
