"""BTPS paper accounts in schema btps. They do not replace BTIS, BTAS, BTSS, BTBS, or BTRS rows."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Identity, Index, Integer, MetaData, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.database.models.base import NAMING, RAO, RATIO, nonnegative
from app.database.models.schema import SubnetLifecycle


class BtpsBase(DeclarativeBase):
    metadata = MetaData(schema="btps", naming_convention=NAMING)


class PaperAccount(BtpsBase):
    __tablename__ = "paper_accounts"
    __table_args__ = (
        UniqueConstraint("name", name="uq_paper_accounts_name"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("initial_tao_rao > 0", name="opening_positive"),
        CheckConstraint(
            "mode IS NULL OR mode IN ('HISTORICAL_REPLAY', 'REALTIME_PAPER')",
            name="mode_known",
        ),
        CheckConstraint(
            "run_id IS NULL OR (length(btrim(run_id)) > 0 AND position('://' in run_id) = 0)",
            name="run_id_plain",
        ),
        CheckConstraint(
            "(mode IS NULL AND run_id IS NULL) OR (mode IS NOT NULL AND run_id IS NOT NULL)",
            name="mode_has_run",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    initial_tao_rao: Mapped[Decimal] = mapped_column(RAO)
    statement: Mapped[str] = mapped_column(Text)
    mode: Mapped[str | None] = mapped_column(Text)
    run_id: Mapped[str | None] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaperEntry(BtpsBase):
    __tablename__ = "paper_entries"
    __table_args__ = (
        UniqueConstraint("account_id", "ref", name="uq_paper_entries_ref"),
        CheckConstraint("kind IN ('deposit', 'withdraw', 'buy', 'sell')", name="kind_known"),
        CheckConstraint(
            "(kind IN ('deposit', 'withdraw') AND lifecycle_id IS NULL AND alpha_rao IS NULL AND tao_rao > 0) OR "
            "(kind = 'buy' AND lifecycle_id IS NOT NULL AND tao_rao > 0 AND alpha_rao > 0) OR "
            "(kind = 'sell' AND lifecycle_id IS NOT NULL AND tao_rao >= 0 AND alpha_rao > 0)",
            name="kind_amounts",
        ),
        nonnegative("tao_rao"),
        nonnegative("alpha_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    ref: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    lifecycle_id: Mapped[int | None] = mapped_column(ForeignKey(SubnetLifecycle.id, ondelete="RESTRICT"))
    tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    alpha_rao: Mapped[Decimal | None] = mapped_column(RAO)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaperWorker(BtpsBase):
    __tablename__ = "paper_workers"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'paused', 'stopped')", name="status_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("requested_rao > 0", name="size_positive"),
        CheckConstraint("max_spot_age_blocks >= 0", name="spot_age"),
        CheckConstraint("max_drawdown_rao IS NULL OR max_drawdown_rao > 0", name="drawdown_cap"),
    )

    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"), primary_key=True)
    status: Mapped[str] = mapped_column(Text)
    requested_rao: Mapped[Decimal] = mapped_column(RAO)
    capital_policy: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    risk_budget: Mapped[Decimal | None] = mapped_column(RATIO)
    stop_distance: Mapped[Decimal | None] = mapped_column(RATIO)
    enforce_reserve: Mapped[bool] = mapped_column(Boolean, default=True)
    require_expiry: Mapped[bool] = mapped_column(Boolean, default=True)
    require_quote: Mapped[bool] = mapped_column(Boolean, default=True)
    require_regime: Mapped[bool] = mapped_column(Boolean, default=True)
    require_correlation: Mapped[bool] = mapped_column(Boolean, default=True)
    require_volatility: Mapped[bool] = mapped_column(Boolean, default=True)
    require_drawdown: Mapped[bool] = mapped_column(Boolean, default=True)
    max_spot_age_blocks: Mapped[int] = mapped_column(Integer, default=5)
    max_drawdown_rao: Mapped[Decimal | None] = mapped_column(RAO)
    last_block: Mapped[int | None] = mapped_column(BigInteger)
    last_signal_id: Mapped[str | None] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    auto_validate: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    auto_validate_hours: Mapped[int | None] = mapped_column(Integer)
    auto_validate_limit: Mapped[int | None] = mapped_column(Integer)
    auto_validate_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaperAttempt(BtpsBase):
    __tablename__ = "paper_attempts"
    __table_args__ = (UniqueConstraint("account_id", "signal_id", name="uq_paper_attempts_signal"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    signal_id: Mapped[str] = mapped_column(Text)
    block_number: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaperReservation(BtpsBase):
    __tablename__ = "paper_reservations"
    __table_args__ = (
        UniqueConstraint("account_id", "signal_id", name="uq_paper_reservations_signal"),
        nonnegative("permitted_rao"),
        CheckConstraint("permitted_rao > 0", name="permit_positive"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    signal_id: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[str] = mapped_column(Text)
    policy_version: Mapped[str] = mapped_column(Text)
    permitted_rao: Mapped[Decimal] = mapped_column(RAO)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaperOrder(BtpsBase):
    __tablename__ = "paper_orders"
    __table_args__ = (
        UniqueConstraint("account_id", "order_key", name="uq_paper_orders_key"),
        Index("ix_paper_orders_account_signal", "account_id", "signal_id"),
        CheckConstraint("status IN ('rejected', 'reserved', 'filled')", name="status_known"),
        CheckConstraint("status <> 'filled' OR action IN ('BUY', 'SELL', 'REDUCE')", name="fill_is_swap"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        nonnegative("requested_rao"),
        nonnegative("permitted_rao"),
        CheckConstraint(
            "mode IS NULL OR mode IN ('HISTORICAL_REPLAY', 'REALTIME_PAPER')",
            name="mode_known",
        ),
        CheckConstraint(
            "run_id IS NULL OR (length(btrim(run_id)) > 0 AND position('://' in run_id) = 0)",
            name="run_id_plain",
        ),
        CheckConstraint(
            "(mode IS NULL AND run_id IS NULL) OR (mode IS NOT NULL AND run_id IS NOT NULL)",
            name="mode_has_run",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    order_key: Mapped[str] = mapped_column(Text)
    signal_id: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[str | None] = mapped_column(Text)
    policy_version: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    requested_rao: Mapped[Decimal | None] = mapped_column(RAO)
    permitted_rao: Mapped[Decimal | None] = mapped_column(RAO)
    mode: Mapped[str | None] = mapped_column(Text)
    run_id: Mapped[str | None] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaperFill(BtpsBase):
    __tablename__ = "paper_fills"
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_paper_fills_order"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        nonnegative("size_rao"),
        nonnegative("output_rao"),
        nonnegative("fee_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_orders.id", ondelete="RESTRICT"))
    block_number: Mapped[int] = mapped_column(BigInteger)
    direction: Mapped[str] = mapped_column(Text)
    size_rao: Mapped[Decimal] = mapped_column(RAO)
    output_rao: Mapped[Decimal] = mapped_column(RAO)
    fee_rao: Mapped[Decimal | None] = mapped_column(RAO)
    execution_evidence: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class PaperSnapshot(BtpsBase):
    __tablename__ = "paper_snapshots"
    __table_args__ = (
        nonnegative("cash_tao_rao"),
        nonnegative("reserved_rao"),
        nonnegative("equity_tao_rao"),
        nonnegative("equity_before_tao_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("btps.paper_orders.id", ondelete="RESTRICT"))
    block_number: Mapped[int | None] = mapped_column(BigInteger)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cash_tao_rao: Mapped[Decimal] = mapped_column(RAO)
    reserved_rao: Mapped[Decimal] = mapped_column(RAO)
    equity_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    equity_before_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    valuation_method: Mapped[str | None] = mapped_column(Text)
    realized_tao_rao: Mapped[Decimal] = mapped_column(RAO)
    holdings_rao: Mapped[dict] = mapped_column(JSONB)


class PaperAlert(BtpsBase):
    __tablename__ = "paper_alerts"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaperLeg(BtpsBase):
    __tablename__ = "paper_legs"
    __table_args__ = (
        CheckConstraint("asset IN ('TAO', 'ALPHA')", name="asset_known"),
        CheckConstraint("(debit_rao IS NULL) <> (credit_rao IS NULL)", name="one_side"),
        CheckConstraint("(asset = 'TAO' AND lifecycle_id IS NULL) OR (asset = 'ALPHA' AND lifecycle_id IS NOT NULL)", name="asset_lifecycle"),
        nonnegative("debit_rao"),
        nonnegative("credit_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    entry_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_entries.id", ondelete="RESTRICT"))
    ref: Mapped[str] = mapped_column(Text)
    asset: Mapped[str] = mapped_column(Text)
    lifecycle_id: Mapped[int | None] = mapped_column(ForeignKey(SubnetLifecycle.id, ondelete="RESTRICT"))
    debit_rao: Mapped[Decimal | None] = mapped_column(RAO)
    credit_rao: Mapped[Decimal | None] = mapped_column(RAO)


class PaperReplayRun(BtpsBase):
    """One historical replay. It is not the real-time worker and it cannot sign."""

    __tablename__ = "paper_replay_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'paused', 'stopped')", name="status_known"),
        CheckConstraint("mode = 'HISTORICAL_REPLAY'", name="mode_historical"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("range_end >= range_start", name="range_ordered"),
        CheckConstraint("requested_rao > 0", name="size_positive"),
        CheckConstraint(
            "(risk_budget IS NULL AND stop_distance IS NULL) OR (risk_budget > 0 AND stop_distance > 0)",
            name="budget_pair",
        ),
        CheckConstraint(
            "returns_text IS NULL OR position('://' in returns_text) = 0",
            name="returns_plain",
        ),
        CheckConstraint("max_spot_age_blocks >= 0", name="spot_age"),
        CheckConstraint("max_drawdown_rao IS NULL OR max_drawdown_rao > 0", name="drawdown_cap"),
    )

    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("btps.paper_accounts.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text)
    range_start: Mapped[int] = mapped_column(BigInteger)
    range_end: Mapped[int] = mapped_column(BigInteger)
    requested_rao: Mapped[Decimal] = mapped_column(RAO)
    capital_policy: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    risk_budget: Mapped[Decimal | None] = mapped_column(RATIO)
    stop_distance: Mapped[Decimal | None] = mapped_column(RATIO)
    enforce_reserve: Mapped[bool] = mapped_column(Boolean, default=True)
    require_expiry: Mapped[bool] = mapped_column(Boolean, default=True)
    require_quote: Mapped[bool] = mapped_column(Boolean, default=True)
    require_regime: Mapped[bool] = mapped_column(Boolean, default=True)
    require_correlation: Mapped[bool] = mapped_column(Boolean, default=True)
    require_volatility: Mapped[bool] = mapped_column(Boolean, default=True)
    require_drawdown: Mapped[bool] = mapped_column(Boolean, default=True)
    max_spot_age_blocks: Mapped[int] = mapped_column(Integer, default=5)
    max_drawdown_rao: Mapped[Decimal | None] = mapped_column(RAO)
    dataset_version: Mapped[str | None] = mapped_column(Text)
    policy_version: Mapped[str] = mapped_column(Text)
    decoder_id: Mapped[str] = mapped_column(Text)
    simulator_version: Mapped[str | None] = mapped_column(Text)
    returns_text: Mapped[str | None] = mapped_column(Text)
    last_block: Mapped[int | None] = mapped_column(BigInteger)
    last_signal_id: Mapped[str | None] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaperReplayAttempt(BtpsBase):
    """One signal visited by a historical replay. A repeat does not post again."""

    __tablename__ = "paper_replay_attempts"
    __table_args__ = (UniqueConstraint("run_id", "signal_id", name="uq_paper_replay_attempts_signal"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("btps.paper_replay_runs.run_id", ondelete="RESTRICT"))
    signal_id: Mapped[str] = mapped_column(Text)
    block_number: Mapped[int] = mapped_column(BigInteger)
    version_id: Mapped[int | None] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
