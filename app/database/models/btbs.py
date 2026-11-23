"""BTBS simulation tables in schema btbs. They do not replace BTIS, BTAS, or BTSS rows."""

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
    Integer,
    MetaData,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.database.models.base import NAMING, RAO, RATIO, USD, nonnegative
from app.database.models.schema import SubnetLifecycle


class BtbsBase(DeclarativeBase):
    metadata = MetaData(schema="btbs", naming_convention=NAMING)


class BacktestRun(BtbsBase):
    __tablename__ = "backtest_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'running', 'completed', 'failed', 'cancelled')",
            name="status_known",
        ),
        CheckConstraint(
            "fidelity_label IN ('restricted-fixture-replay', 'unverified-warehouse', 'quoted-warehouse-replay')",
            name="fidelity_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        CheckConstraint(
            "supported_parser = false OR spec_version IN (491, 492, 493)",
            name="parser_supported_spec",
        ),
        CheckConstraint("status <> 'failed' OR error IS NOT NULL", name="failure_explained"),
        UniqueConstraint("run_key", name="uq_backtest_runs_run_key"),
        nonnegative("initial_capital_rao"),
        nonnegative("order_size_rao"),
        nonnegative("final_value_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    status: Mapped[str] = mapped_column(Text)
    fidelity_label: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    config_hash: Mapped[str] = mapped_column(Text)
    code_commit: Mapped[str | None] = mapped_column(Text)
    seed: Mapped[int | None] = mapped_column(BigInteger)
    network: Mapped[str] = mapped_column(Text)
    genesis_hash: Mapped[str | None] = mapped_column(Text)
    spec_version: Mapped[int | None] = mapped_column(Integer)
    supported_parser: Mapped[bool] = mapped_column(Boolean)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)
    statement: Mapped[str] = mapped_column(Text)
    run_key: Mapped[str | None] = mapped_column(Text)
    strategy: Mapped[str | None] = mapped_column(Text)
    strategy_version: Mapped[str | None] = mapped_column(Text)
    strategy_config: Mapped[dict | None] = mapped_column(JSONB)
    netuids: Mapped[list | None] = mapped_column(JSONB)
    from_block: Mapped[int | None] = mapped_column(BigInteger)
    to_block: Mapped[int | None] = mapped_column(BigInteger)
    initial_capital_rao: Mapped[Decimal | None] = mapped_column(RAO)
    order_size_rao: Mapped[Decimal | None] = mapped_column(RAO)
    execution_model: Mapped[str | None] = mapped_column(Text)
    final_value_rao: Mapped[Decimal | None] = mapped_column(RAO)
    net_pnl_rao: Mapped[Decimal | None] = mapped_column(RAO)
    total_return: Mapped[Decimal | None] = mapped_column(RATIO)
    error: Mapped[str | None] = mapped_column(Text)


class BacktestDataManifest(BtbsBase):
    __tablename__ = "backtest_data_manifests"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    source: Mapped[str] = mapped_column(Text)
    dataset_version: Mapped[str] = mapped_column(Text)
    coverage: Mapped[dict] = mapped_column(JSONB)
    start_block: Mapped[int | None] = mapped_column(BigInteger)
    end_block: Mapped[int | None] = mapped_column(BigInteger)
    checksum: Mapped[str | None] = mapped_column(Text)


class BacktestStrategyVersion(BtbsBase):
    __tablename__ = "backtest_strategy_versions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    strategy_id: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    parameter_snapshot: Mapped[dict] = mapped_column(JSONB)


class BacktestOrder(BtbsBase):
    __tablename__ = "backtest_orders"
    __table_args__ = (
        CheckConstraint(
            "action IN ('BUY', 'HOLD', 'REDUCE', 'SELL', 'NO_SIGNAL', 'BLOCKED')",
            name="action_known",
        ),
        CheckConstraint(
            "status IN ('intent', 'filled', 'rejected', 'cancelled')",
            name="status_known",
        ),
        CheckConstraint(
            "status <> 'rejected' OR rejection_reason IS NOT NULL",
            name="rejection_explained",
        ),
        nonnegative("requested_size_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    signal_id: Mapped[str] = mapped_column(Text)
    lifecycle_id: Mapped[int | None] = mapped_column(ForeignKey(SubnetLifecycle.id, ondelete="RESTRICT"))
    netuid: Mapped[int | None] = mapped_column(Integer)
    as_of_block: Mapped[int] = mapped_column(BigInteger)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(Text)
    requested_size_rao: Mapped[Decimal | None] = mapped_column(RAO)
    status: Mapped[str] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)


class BacktestFill(BtbsBase):
    __tablename__ = "backtest_fills"
    __table_args__ = (
        CheckConstraint("quality IN ('not_observed', 'fixture', 'runtime_quote')", name="quality_known"),
        CheckConstraint(
            "quality <> 'runtime_quote' OR (quantity_rao IS NOT NULL AND tao_rao IS NOT NULL AND quote_block IS NOT NULL)",
            name="quoted_fill_complete",
        ),
        nonnegative("tao_rao"),
        nonnegative("spot_rao"),
        CheckConstraint(
            "quality <> 'not_observed' OR ("
            "quantity_rao IS NULL AND price_rao IS NULL AND fee_rao IS NULL)",
            name="unobserved_fill_empty",
        ),
        nonnegative("quantity_rao"),
        nonnegative("price_rao"),
        nonnegative("fee_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_orders.id", ondelete="RESTRICT"))
    quantity_rao: Mapped[Decimal | None] = mapped_column(RAO)
    price_rao: Mapped[Decimal | None] = mapped_column(RAO)
    fee_rao: Mapped[Decimal | None] = mapped_column(RAO)
    fee_asset: Mapped[str | None] = mapped_column(Text)
    quality: Mapped[str] = mapped_column(Text)
    pool_block: Mapped[int | None] = mapped_column(BigInteger)
    tao_rao: Mapped[Decimal | None] = mapped_column(RAO)
    quote_block: Mapped[int | None] = mapped_column(BigInteger)
    quote_direction: Mapped[str | None] = mapped_column(Text)
    quote_size_rao: Mapped[Decimal | None] = mapped_column(RAO)
    spot_rao: Mapped[Decimal | None] = mapped_column(RAO)
    cost_vs_spot_rao: Mapped[Decimal | None] = mapped_column(RAO)
    model_version: Mapped[str | None] = mapped_column(Text)


class BacktestLedgerEntry(BtbsBase):
    __tablename__ = "backtest_ledger_entries"
    __table_args__ = (
        CheckConstraint("(debit_rao IS NULL) <> (credit_rao IS NULL)", name="one_side"),
        nonnegative("debit_rao"),
        nonnegative("credit_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("btbs.backtest_orders.id", ondelete="RESTRICT"))
    asset: Mapped[str] = mapped_column(Text)
    debit_rao: Mapped[Decimal | None] = mapped_column(RAO)
    credit_rao: Mapped[Decimal | None] = mapped_column(RAO)
    event_ref: Mapped[str | None] = mapped_column(Text)


class BacktestPosition(BtbsBase):
    __tablename__ = "backtest_positions"
    __table_args__ = (
        nonnegative("quantity_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    lifecycle_id: Mapped[int | None] = mapped_column(ForeignKey(SubnetLifecycle.id, ondelete="RESTRICT"))
    quantity_rao: Mapped[Decimal | None] = mapped_column(RAO)
    realized_pnl_rao: Mapped[Decimal | None] = mapped_column(RAO)
    unrealized_pnl_rao: Mapped[Decimal | None] = mapped_column(RAO)


class BacktestEquityPoint(BtbsBase):
    __tablename__ = "backtest_equity_points"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tao_equity_rao: Mapped[Decimal | None] = mapped_column(RAO)
    usd_equity: Mapped[Decimal | None] = mapped_column(USD)
    block_number: Mapped[int | None] = mapped_column(BigInteger)
    cash_tao_rao: Mapped[Decimal | None] = mapped_column(RAO)


class BacktestMetric(BtbsBase):
    __tablename__ = "backtest_metrics"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)
    definition_version: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal | None] = mapped_column(RATIO)
    applicable: Mapped[bool] = mapped_column(Boolean)


class BacktestValidationFold(BtbsBase):
    __tablename__ = "backtest_validation_folds"
    __table_args__ = (
        UniqueConstraint("run_id", "fold_index", name="uq_backtest_validation_folds_fold"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    fold_index: Mapped[int] = mapped_column(Integer)
    train_start_block: Mapped[int | None] = mapped_column(BigInteger)
    train_end_block: Mapped[int | None] = mapped_column(BigInteger)
    test_start_block: Mapped[int | None] = mapped_column(BigInteger)
    test_end_block: Mapped[int | None] = mapped_column(BigInteger)
    parameters: Mapped[dict] = mapped_column(JSONB)


class BacktestOptimizationTrial(BtbsBase):
    __tablename__ = "backtest_optimization_trials"
    __table_args__ = (
        UniqueConstraint("run_id", "trial_index", name="uq_backtest_optimization_trials_trial"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    trial_index: Mapped[int] = mapped_column(Integer)
    config_hash: Mapped[str] = mapped_column(Text)
    outcome: Mapped[dict | None] = mapped_column(JSONB)
    failed: Mapped[bool] = mapped_column(Boolean)


class BacktestWarning(BtbsBase):
    __tablename__ = "backtest_warnings"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(Text)
    detail: Mapped[str] = mapped_column(Text)


class BacktestArtifact(BtbsBase):
    __tablename__ = "backtest_artifacts"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("btbs.backtest_runs.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(Text)
    uri: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str | None] = mapped_column(Text)


class ResearchTables(DeclarativeBase):
    """Research datasets. Kept off BtbsBase so revision 0005 does not create this table."""

    metadata = MetaData(schema="btbs", naming_convention=NAMING)


class ResearchDataset(ResearchTables):
    """One versioned read of stored rows. A rejected period is recorded and is not a dataset."""

    __tablename__ = "research_datasets"
    __table_args__ = (
        CheckConstraint("status IN ('accepted', 'rejected')", name="status_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint(
            "(status = 'accepted' AND rejection IS NULL AND checkpoint_block IS NOT NULL) OR "
            "(status = 'rejected' AND rejection IS NOT NULL)",
            name="rejection_matches_status",
        ),
        UniqueConstraint("checksum", name="uq_research_datasets_checksum"),
        nonnegative("from_block"),
        nonnegative("to_block"),
        nonnegative("checkpoint_block"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    checkpoint_block: Mapped[int | None] = mapped_column(BigInteger)
    source_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    features: Mapped[list] = mapped_column(JSONB)
    coverage: Mapped[dict] = mapped_column(JSONB)
    checksum: Mapped[str] = mapped_column(Text)
    rejection: Mapped[str | None] = mapped_column(Text)
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class ResearchHypothesis(ResearchTables):
    """One research rule bound to a dataset. Status stays outside VALIDATED."""

    __tablename__ = "research_hypotheses"
    __table_args__ = (
        CheckConstraint("state IN ('ready', 'blocked')", name="state_known"),
        CheckConstraint(
            "(state = 'blocked' AND blocked_reason IS NOT NULL) OR (state = 'ready' AND blocked_reason IS NULL)",
            name="block_explained",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "name", name="uq_research_hypotheses_name"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)
    strategy_version: Mapped[str] = mapped_column(Text)
    config_hash: Mapped[str] = mapped_column(Text)
    hypothesis: Mapped[str] = mapped_column(Text)
    features: Mapped[list] = mapped_column(JSONB)
    parameters: Mapped[dict] = mapped_column(JSONB)
    eligibility: Mapped[str] = mapped_column(Text)
    entry: Mapped[str] = mapped_column(Text)
    exit: Mapped[str] = mapped_column(Text)
    risk: Mapped[str] = mapped_column(Text)
    execution_assumption: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    bound_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchComparison(ResearchTables):
    """Aligned research rules. A missing return stays empty, and nothing is ranked."""

    __tablename__ = "research_comparisons"
    __table_args__ = (
        CheckConstraint("evaluation IN ('exploratory', 'locked_out_of_sample')", name="evaluation_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("checksum", name="uq_research_comparisons_checksum"),
        nonnegative("from_block"),
        nonnegative("to_block"),
        nonnegative("initial_capital_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    evaluation: Mapped[str] = mapped_column(Text)
    names: Mapped[list] = mapped_column(JSONB)
    pairs: Mapped[list] = mapped_column(JSONB)
    execution_model: Mapped[str] = mapped_column(Text)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    initial_capital_rao: Mapped[int] = mapped_column(BigInteger)
    fee_rate: Mapped[int | None] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(Text)
    compared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchApproval(ResearchTables):
    """An operator review of one hypothesis. A refusal does not open a paper account."""

    __tablename__ = "research_approvals"
    __table_args__ = (
        CheckConstraint("state IN ('refused', 'approved')", name="state_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        CheckConstraint("paper_account_id IS NULL OR state = 'approved'", name="account_requires_approval"),
        UniqueConstraint("dataset_id", "hypothesis_name", name="uq_research_approvals_hypothesis"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    hypothesis_name: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    checks: Mapped[list] = mapped_column(JSONB)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)
