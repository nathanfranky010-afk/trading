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
            "supported_parser = false OR spec_version IS NOT NULL",
            name="ck_backtest_runs_parser_supported_spec",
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


class StrategyCandidate(ResearchTables):
    """One versioned selection decision. A failed Mission 12 check stays rejected."""

    __tablename__ = "strategy_candidates"
    __table_args__ = (
        CheckConstraint("decision IN ('rejected', 'selected')", name="decision_known"),
        CheckConstraint(
            "(decision = 'selected' AND approval_id IS NOT NULL) OR decision = 'rejected'",
            name="selection_requires_approval",
        ),
        CheckConstraint("ranked_by_return = false", name="not_ranked_by_return"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "hypothesis_id", "rule_version", name="uq_strategy_candidates_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    hypothesis_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_hypotheses.id", ondelete="RESTRICT"))
    approval_id: Mapped[int | None] = mapped_column(ForeignKey("btbs.research_approvals.id", ondelete="RESTRICT"))
    hypothesis_name: Mapped[str] = mapped_column(Text)
    rule_version: Mapped[str] = mapped_column(Text)
    strategy_version: Mapped[str] = mapped_column(Text)
    config_hash: Mapped[str] = mapped_column(Text)
    dataset_checksum: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    checks: Mapped[list] = mapped_column(JSONB)
    ranked_by_return: Mapped[bool] = mapped_column(Boolean)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioVersion(ResearchTables):
    """One virtual book. Cash holds the unallocated reserve, and nothing is signed."""

    __tablename__ = "portfolio_versions"
    __table_args__ = (
        CheckConstraint("initial_capital_rao > 0", name="capital_positive"),
        CheckConstraint("cash_rao >= 0 AND cash_rao <= initial_capital_rao", name="cash_within_capital"),
        CheckConstraint("covariance_status IN ('unavailable')", name="covariance_known"),
        CheckConstraint("liquidity_status IN ('not_applied')", name="liquidity_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "policy_version", "initial_capital_rao", name="uq_portfolio_versions_capital"),
        nonnegative("checkpoint_block"),
        nonnegative("correlation_rows"),
        nonnegative("cash_rao"),
        nonnegative("initial_capital_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    policy_version: Mapped[str] = mapped_column(Text)
    dataset_checksum: Mapped[str] = mapped_column(Text)
    checkpoint_block: Mapped[int] = mapped_column(BigInteger)
    initial_capital_rao: Mapped[int] = mapped_column(BigInteger)
    cash_rao: Mapped[int] = mapped_column(BigInteger)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    covariance_status: Mapped[str] = mapped_column(Text)
    covariance_reason: Mapped[str] = mapped_column(Text)
    liquidity_status: Mapped[str] = mapped_column(Text)
    selected_names: Mapped[list] = mapped_column(JSONB)
    checksum: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    constructed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioWeight(ResearchTables):
    """One integer weight. Basis points on a version sum to 10,000."""

    __tablename__ = "portfolio_weights"
    __table_args__ = (
        CheckConstraint("kind IN ('strategy', 'cash')", name="kind_known"),
        CheckConstraint(
            "(kind = 'cash' AND name = 'cash') OR (kind = 'strategy' AND name <> 'cash')",
            name="cash_name",
        ),
        CheckConstraint("basis_points >= 0 AND basis_points <= 10000", name="basis_points_range"),
        UniqueConstraint("portfolio_id", "name", name="uq_portfolio_weights_name"),
        nonnegative("amount_rao"),
        nonnegative("basis_points"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(ForeignKey("btbs.portfolio_versions.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    basis_points: Mapped[int] = mapped_column(Integer)
    amount_rao: Mapped[int] = mapped_column(BigInteger)


class AllocationMethod(ResearchTables):
    """One method judged against a stored book. The holdout block is not scored."""

    __tablename__ = "allocation_methods"
    __table_args__ = (
        CheckConstraint(
            "method IN ('equal_weight', 'risk_budget', 'volatility_adjusted', 'mean_variance', 'robust_covariance', 'liquidity_constrained')",
            name="method_known",
        ),
        CheckConstraint(
            "(status = 'applied' AND method = 'equal_weight') OR status = 'unavailable'",
            name="status_known",
        ),
        CheckConstraint("holdout_scored = false", name="holdout_unscored"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("portfolio_id", "method", name="uq_allocation_methods_method"),
        nonnegative("holdout_block"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(ForeignKey("btbs.portfolio_versions.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    holdout_block: Mapped[int] = mapped_column(BigInteger)
    holdout_scored: Mapped[bool] = mapped_column(Boolean)
    operator: Mapped[str] = mapped_column(Text)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioProposal(ResearchTables):
    """One buy sent through BTRS. A rejection permits no rao and posts no paper fill."""

    __tablename__ = "portfolio_proposals"
    __table_args__ = (
        CheckConstraint("verdict = 'REJECT'", name="rejected"),
        CheckConstraint("permitted_rao IS NULL", name="no_permit"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        UniqueConstraint("portfolio_id", name="uq_portfolio_proposals_portfolio"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(ForeignKey("btbs.portfolio_versions.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    signal_id: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    permitted_rao: Mapped[int | None] = mapped_column(BigInteger)
    operator: Mapped[str] = mapped_column(Text)
    proposed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)


class RebalanceDecision(ResearchTables):
    """One comparison of a book with its stored weights. An unchanged book stores no trade."""

    __tablename__ = "rebalance_decisions"
    __table_args__ = (
        CheckConstraint("decision = 'unchanged'", name="decision_known"),
        CheckConstraint("trade_count = 0", name="no_trade"),
        CheckConstraint("drift_basis_points = 0", name="no_drift"),
        CheckConstraint("turnover_names = 0", name="no_turnover"),
        CheckConstraint("fee_rao IS NULL", name="fee_not_invented"),
        CheckConstraint("price_impact IS NULL", name="impact_not_invented"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("portfolio_id", "policy_version", name="uq_rebalance_decisions_policy"),
        nonnegative("drift_basis_points"),
        nonnegative("turnover_names"),
        nonnegative("trade_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(ForeignKey("btbs.portfolio_versions.id", ondelete="RESTRICT"))
    policy_version: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(Text)
    drift_basis_points: Mapped[int] = mapped_column(Integer)
    turnover_names: Mapped[int] = mapped_column(Integer)
    trade_count: Mapped[int] = mapped_column(Integer)
    fee_rao: Mapped[int | None] = mapped_column(BigInteger)
    price_impact: Mapped[Decimal | None] = mapped_column(RATIO)
    operator: Mapped[str] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperExperiment(ResearchTables):
    """One virtual experiment. An account exists only after an approved review."""

    __tablename__ = "paper_experiments"
    __table_args__ = (
        CheckConstraint("state IN ('not_opened', 'opened')", name="state_known"),
        CheckConstraint(
            "(state = 'not_opened' AND paper_account_id IS NULL) OR (state = 'opened' AND paper_account_id IS NOT NULL)",
            name="account_matches_state",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("portfolio_id", name="uq_paper_experiments_portfolio"),
        nonnegative("intended_capital_rao"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(ForeignKey("btbs.portfolio_versions.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    intended_capital_rao: Mapped[int] = mapped_column(BigInteger)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    reviews: Mapped[list] = mapped_column(JSONB)
    operator: Mapped[str] = mapped_column(Text)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ExperimentAttribution(ResearchTables):
    """One attribution. An empty paper ledger leaves the return columns empty."""

    __tablename__ = "experiment_attributions"
    __table_args__ = (
        CheckConstraint("closed_trades = 0", name="no_closed_trades"),
        CheckConstraint("net_pnl_rao IS NULL", name="net_not_invented"),
        CheckConstraint("realized_pnl_rao IS NULL", name="realized_not_invented"),
        CheckConstraint("unrealized_pnl_rao IS NULL", name="unrealized_not_invented"),
        CheckConstraint("total_return IS NULL", name="return_not_invented"),
        CheckConstraint("max_drawdown_rao IS NULL", name="drawdown_not_invented"),
        CheckConstraint("sharpe IS NULL", name="sharpe_not_computed"),
        CheckConstraint("fees_rao IS NULL", name="fees_not_invented"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("experiment_id", name="uq_experiment_attributions_experiment"),
        nonnegative("cash_basis_points"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("btbs.paper_experiments.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    closed_trades: Mapped[int] = mapped_column(Integer)
    net_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    realized_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    unrealized_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    total_return: Mapped[Decimal | None] = mapped_column(RATIO)
    max_drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    sharpe: Mapped[Decimal | None] = mapped_column(RATIO)
    fees_rao: Mapped[int | None] = mapped_column(BigInteger)
    cash_basis_points: Mapped[int] = mapped_column(Integer)
    strategy_pnl: Mapped[dict] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    attributed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class MonitoringBaseline(ResearchTables):
    """One immutable reference. An empty out-of-sample record stays insufficient."""

    __tablename__ = "monitoring_baselines"
    __table_args__ = (
        CheckConstraint("status IN ('INSUFFICIENT_DATA', 'frozen')", name="status_known"),
        CheckConstraint(
            "(status = 'INSUFFICIENT_DATA' AND reference_pnl_rao IS NULL) OR (status = 'frozen' AND reference_pnl_rao IS NOT NULL)",
            name="reference_matches_status",
        ),
        CheckConstraint("holdout_scored = false", name="holdout_unscored"),
        CheckConstraint("min_closed_trades >= 2", name="sample_floor"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "hypothesis_name", "rule_version", name="uq_monitoring_baselines_version"),
        nonnegative("checkpoint_block"),
        nonnegative("journal_entries"),
        nonnegative("min_closed_trades"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    hypothesis_name: Mapped[str] = mapped_column(Text)
    rule_version: Mapped[str] = mapped_column(Text)
    strategy_version: Mapped[str] = mapped_column(Text)
    config_hash: Mapped[str] = mapped_column(Text)
    dataset_version: Mapped[str] = mapped_column(Text)
    dataset_checksum: Mapped[str] = mapped_column(Text)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    checkpoint_block: Mapped[int] = mapped_column(BigInteger)
    holdout_block: Mapped[int] = mapped_column(BigInteger)
    holdout_scored: Mapped[bool] = mapped_column(Boolean)
    parameters: Mapped[dict] = mapped_column(JSONB)
    features: Mapped[list] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    reference_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    min_closed_trades: Mapped[int] = mapped_column(Integer)
    journal_entries: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    frozen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class MonitoringEvaluation(ResearchTables):
    """One paper-ledger evaluation. An empty journal leaves every return empty."""

    __tablename__ = "monitoring_evaluations"
    __table_args__ = (
        CheckConstraint("status = 'INSUFFICIENT_DATA'", name="status_known"),
        CheckConstraint("closed_trades = 0", name="no_closed_trades"),
        CheckConstraint("net_pnl_rao IS NULL", name="net_not_invented"),
        CheckConstraint("realized_pnl_rao IS NULL", name="realized_not_invented"),
        CheckConstraint("unrealized_pnl_rao IS NULL", name="unrealized_not_invented"),
        CheckConstraint("max_drawdown_rao IS NULL", name="drawdown_not_invented"),
        CheckConstraint("volatility IS NULL", name="volatility_not_invented"),
        CheckConstraint("sharpe IS NULL", name="sharpe_not_computed"),
        CheckConstraint("sortino IS NULL", name="sortino_not_computed"),
        CheckConstraint("fees_rao IS NULL", name="fees_not_invented"),
        CheckConstraint("turnover IS NULL", name="turnover_not_invented"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("baseline_id", name="uq_monitoring_evaluations_baseline"),
        nonnegative("journal_entries"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    baseline_id: Mapped[int] = mapped_column(ForeignKey("btbs.monitoring_baselines.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    closed_trades: Mapped[int] = mapped_column(Integer)
    journal_entries: Mapped[int] = mapped_column(Integer)
    net_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    realized_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    unrealized_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    max_drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    sharpe: Mapped[Decimal | None] = mapped_column(RATIO)
    sortino: Mapped[Decimal | None] = mapped_column(RATIO)
    fees_rao: Mapped[int | None] = mapped_column(BigInteger)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    note: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class MonitoringDrift(ResearchTables):
    """One drift reading. It does not open a risk decision."""

    __tablename__ = "monitoring_drift"
    __table_args__ = (
        CheckConstraint("status = 'INSUFFICIENT_DATA'", name="status_known"),
        CheckConstraint("closed_trades < 2", name="below_sample_floor"),
        CheckConstraint("risk_decision_id IS NULL", name="no_risk_action"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("evaluation_id", name="uq_monitoring_drift_evaluation"),
        nonnegative("closed_trades"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("btbs.monitoring_evaluations.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    closed_trades: Mapped[int] = mapped_column(Integer)
    methods: Mapped[list] = mapped_column(JSONB)
    risk_decision_id: Mapped[int | None] = mapped_column(BigInteger)
    operator: Mapped[str] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class MonitoringQuality(ResearchTables):
    """One point-in-time data-quality reading. A missing regime is not a market label."""

    __tablename__ = "monitoring_quality"
    __table_args__ = (
        CheckConstraint("status = 'data_quality'", name="status_known"),
        CheckConstraint("regime_label IS NULL", name="no_invented_label"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "rule_version", name="uq_monitoring_quality_version"),
        nonnegative("checkpoint_block"),
        nonnegative("analytics_block"),
        nonnegative("live_block"),
        nonnegative("lag_blocks"),
        nonnegative("regime_rows"),
        nonnegative("correlation_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    checkpoint_block: Mapped[int] = mapped_column(BigInteger)
    analytics_block: Mapped[int | None] = mapped_column(BigInteger)
    live_block: Mapped[int | None] = mapped_column(BigInteger)
    lag_blocks: Mapped[int | None] = mapped_column(Integer)
    regime_rows: Mapped[int] = mapped_column(Integer)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    regime_label: Mapped[str | None] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class MonitoringAction(ResearchTables):
    """One BTRS response to a monitoring reading. Exposure is not increased."""

    __tablename__ = "monitoring_actions"
    __table_args__ = (
        CheckConstraint("action IN ('maintain', 'reduce', 'block', 'suspend', 'review')", name="action_known"),
        CheckConstraint("verdict = 'REJECT'", name="rejected"),
        CheckConstraint("permitted_rao IS NULL", name="no_permit"),
        CheckConstraint("risk_budget IS NULL AND stop_distance IS NULL", name="caps_unset"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "rule_version", name="uq_monitoring_actions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    policy_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    btrs_reason: Mapped[str] = mapped_column(Text)
    permitted_rao: Mapped[int | None] = mapped_column(BigInteger)
    risk_budget: Mapped[Decimal | None] = mapped_column(RATIO)
    stop_distance: Mapped[Decimal | None] = mapped_column(RATIO)
    operator: Mapped[str] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class MonitoringLifecycle(ResearchTables):
    """One lifecycle event. The strategy registry is left unchanged."""

    __tablename__ = "monitoring_lifecycles"
    __table_args__ = (
        CheckConstraint(
            "state IN ('CANDIDATE', 'PAPER_ACTIVE', 'WATCH', 'REDUCED', 'SUSPENDED', 'RETIRED')",
            name="state_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("dataset_id", "hypothesis_name", "rule_version", "state", name="uq_monitoring_lifecycles_state"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    hypothesis_name: Mapped[str] = mapped_column(Text)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    action_id: Mapped[int] = mapped_column(ForeignKey("btbs.monitoring_actions.id", ondelete="RESTRICT"))
    operator: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class CertificationRequirement(ResearchTables):
    """One versioned certification requirement. A missing test is not a pass."""

    __tablename__ = "certification_requirements"
    __table_args__ = (
        CheckConstraint("critical IN (true, false)", name="critical_known"),
        UniqueConstraint("code", name="uq_certification_requirements_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    code: Mapped[str] = mapped_column(Text)
    critical: Mapped[bool] = mapped_column(Boolean)
    owner: Mapped[str] = mapped_column(Text)
    test_id: Mapped[str] = mapped_column(Text)
    depends_on: Mapped[str | None] = mapped_column(Text)


class CertificationResult(ResearchTables):
    """One immutable certification reading. The registry does not store a pass."""

    __tablename__ = "certification_results"
    __table_args__ = (
        CheckConstraint("state IN ('PASS', 'CONDITIONAL', 'FAIL', 'NOT_EVALUATED')", name="state_known"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("requirement_id", "rule_version", name="uq_certification_results_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_requirements.id", ondelete="RESTRICT"))
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(Text)
    invalidation: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class OperationalReview(ResearchTables):
    """One operational review. A schedule and a recipient stay empty, and no strategy is changed."""

    __tablename__ = "operational_reviews"
    __table_args__ = (
        CheckConstraint("schedule IS NULL AND recipient IS NULL", name="no_schedule"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_operational_reviews_version"),
        nonnegative("lag_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    btas_status: Mapped[str] = mapped_column(Text)
    lag_blocks: Mapped[int] = mapped_column(BigInteger)
    live_block: Mapped[int] = mapped_column(BigInteger)
    analytics_block: Mapped[int] = mapped_column(BigInteger)
    schedule: Mapped[str | None] = mapped_column(Text)
    recipient: Mapped[str | None] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class CertificationRenewal(ResearchTables):
    """One renewal reading. An empty expiry is not a pass."""

    __tablename__ = "certification_renewals"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="renewal_failed"),
        CheckConstraint("expires_at IS NULL", name="no_expiry_pass"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_certification_renewals_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    code_hash_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    operator: Mapped[str] = mapped_column(Text)
    renewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StrategyHealth(ResearchTables):
    """One health reading from an empty journal. A stored simulation loss is not drift."""

    __tablename__ = "strategy_health"
    __table_args__ = (
        CheckConstraint("status = 'INSUFFICIENT_DATA'", name="health_insufficient"),
        CheckConstraint("closed_trades = 0 AND min_closed_trades = 2", name="below_closed_trade_floor"),
        CheckConstraint(
            "net_pnl_tao_rao IS NULL AND max_drawdown_tao_rao IS NULL AND volatility IS NULL "
            "AND sharpe IS NULL AND sortino IS NULL AND fees_tao_rao IS NULL AND turnover IS NULL",
            name="performance_empty",
        ),
        CheckConstraint("copied_run_id IS NULL AND cusum IS NULL", name="no_copied_loss"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_strategy_health_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    closed_trades: Mapped[int] = mapped_column(BigInteger)
    min_closed_trades: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    net_pnl_tao_rao: Mapped[int | None] = mapped_column(BigInteger)
    max_drawdown_tao_rao: Mapped[int | None] = mapped_column(BigInteger)
    volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    sharpe: Mapped[Decimal | None] = mapped_column(RATIO)
    sortino: Mapped[Decimal | None] = mapped_column(RATIO)
    fees_tao_rao: Mapped[int | None] = mapped_column(BigInteger)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    cusum: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchImprovement(ResearchTables):
    """One blocked research record. The holdout is not searched."""

    __tablename__ = "research_improvements"
    __table_args__ = (
        CheckConstraint("status = 'blocked'", name="improvement_blocked"),
        CheckConstraint("cross_subnet = false AND holdout_searched = false", name="holdout_not_searched"),
        CheckConstraint("test_pnl_rao IS NULL", name="no_test_pnl"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_improvements_version"),
        nonnegative("accepted_datasets"),
        nonnegative("test_pnl_rows"),
        nonnegative("fee_rates"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    test_pnl_rows: Mapped[int] = mapped_column(BigInteger)
    test_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    fee_rates: Mapped[int] = mapped_column(BigInteger)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ChampionComparison(ResearchTables):
    """One comparison with no champion. No capital is posted."""

    __tablename__ = "champion_comparisons"
    __table_args__ = (
        CheckConstraint("state = 'not_compared'", name="comparison_not_made"),
        CheckConstraint("posted_rao IS NULL AND recommendation IS NULL", name="no_capital_posted"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_champion_comparisons_version"),
        nonnegative("paper_accounts"),
        nonnegative("approved_reviews"),
        nonnegative("paper_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    approved_reviews: Mapped[int] = mapped_column(BigInteger)
    paper_active: Mapped[int] = mapped_column(BigInteger)
    posted_rao: Mapped[int | None] = mapped_column(BigInteger)
    recommendation: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    compared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PromotionRequest(ResearchTables):
    """One refused promotion. Governance is not granted by this row."""

    __tablename__ = "promotion_requests"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="promotion_refused"),
        CheckConstraint("paper_account_id IS NULL", name="no_account_opened"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_promotion_requests_version"),
        nonnegative("paper_accounts"),
        nonnegative("approved_reviews"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    approved_reviews: Mapped[int] = mapped_column(BigInteger)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class OperationalRollback(ResearchTables):
    """One unavailable rollback. Nothing is restored."""

    __tablename__ = "operational_rollbacks"
    __table_args__ = (
        CheckConstraint("state = 'unavailable'", name="rollback_unavailable"),
        CheckConstraint("restored_approval_id IS NULL AND restored_status IS NULL", name="nothing_restored"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_operational_rollbacks_version"),
        nonnegative("paper_accounts"),
        nonnegative("approved_reviews"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    approved_reviews: Mapped[int] = mapped_column(BigInteger)
    restored_approval_id: Mapped[int | None] = mapped_column(BigInteger)
    restored_status: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityReading(ResearchTables):
    """Stored lag and the paused archive job. Latency stays unmeasured."""

    __tablename__ = "reliability_readings"
    __table_args__ = (
        CheckConstraint("recovery_time = 'NOT_EVALUATED'", name="recovery_unevaluated"),
        CheckConstraint("latency_evidence = 'not measured'", name="latency_unmeasured"),
        CheckConstraint("target_ms IS NULL", name="no_invented_target"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_readings_version"),
        nonnegative("lag_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    lag_blocks: Mapped[int] = mapped_column(BigInteger)
    live_block: Mapped[int] = mapped_column(BigInteger)
    analytics_block: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    recovery_time: Mapped[str] = mapped_column(Text)
    latency_evidence: Mapped[str] = mapped_column(Text)
    target_ms: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class OperationalReport(ResearchTables):
    """One stored report. Delivery is not claimed."""

    __tablename__ = "operational_reports"
    __table_args__ = (
        CheckConstraint("delivery = 'not_sent'", name="report_not_sent"),
        CheckConstraint("recipient IS NULL", name="no_recipient"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_operational_reports_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    delivery: Mapped[str] = mapped_column(Text)
    recipient: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioDataset(ResearchTables):
    """One rejected portfolio window. A missing return stays empty."""

    __tablename__ = "portfolio_datasets"
    __table_args__ = (
        CheckConstraint("status = 'rejected'", name="dataset_rejected"),
        CheckConstraint("filled_returns = 0 AND return_rao IS NULL", name="no_filled_return"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_datasets_version"),
        nonnegative("from_block"),
        nonnegative("to_block"),
        nonnegative("gap_blocks"),
        nonnegative("filled_returns"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    research_dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(Text)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    filled_returns: Mapped[int] = mapped_column(BigInteger)
    return_rao: Mapped[int | None] = mapped_column(BigInteger)
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioCovariance(ResearchTables):
    """One unavailable covariance reading. No shrinkage estimate is stored."""

    __tablename__ = "portfolio_covariances"
    __table_args__ = (
        CheckConstraint("status = 'unavailable'", name="covariance_unavailable"),
        CheckConstraint("shrinkage IS NULL AND condition_number IS NULL", name="no_invented_estimator"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_covariances_version"),
        nonnegative("correlation_rows"),
        nonnegative("required_buckets"),
        nonnegative("stored_buckets"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    correlation_rows: Mapped[int] = mapped_column(BigInteger)
    required_buckets: Mapped[int] = mapped_column(BigInteger)
    stored_buckets: Mapped[int] = mapped_column(BigInteger)
    shrinkage: Mapped[str | None] = mapped_column(Text)
    condition_number: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class CapitalEfficiency(ResearchTables):
    """One insufficient capital reading. A stored simulation loss is not a contribution."""

    __tablename__ = "capital_efficiency"
    __table_args__ = (
        CheckConstraint("status = 'INSUFFICIENT_DATA'", name="efficiency_insufficient"),
        CheckConstraint(
            "utilization IS NULL AND unallocated_rao IS NULL AND turnover IS NULL AND drawdown_contribution_rao IS NULL",
            name="efficiency_empty",
        ),
        CheckConstraint("copied_run_id IS NULL", name="no_copied_run"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_capital_efficiency_version"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    utilization: Mapped[Decimal | None] = mapped_column(RATIO)
    unallocated_rao: Mapped[int | None] = mapped_column(BigInteger)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    drawdown_contribution_rao: Mapped[int | None] = mapped_column(BigInteger)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioOptimization(ResearchTables):
    """One unavailable allocation method. No solver weight is stored."""

    __tablename__ = "portfolio_optimizations"
    __table_args__ = (
        CheckConstraint(
            "method IN ('equal_weight', 'risk_budget', 'volatility_adjusted', 'mean_variance', 'robust_covariance', 'liquidity_constrained')",
            name="method_known",
        ),
        CheckConstraint("status = 'unavailable'", name="optimization_unavailable"),
        CheckConstraint("holdout_scored = false AND risk_aversion IS NULL", name="holdout_unscored"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", "method", name="uq_portfolio_optimizations_method"),
        nonnegative("portfolio_books"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    portfolio_books: Mapped[int] = mapped_column(BigInteger)
    holdout_scored: Mapped[bool] = mapped_column(Boolean)
    risk_aversion: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioLiquidity(ResearchTables):
    """One unapplied liquidity reading. A stored impact of zero is not a measurement."""

    __tablename__ = "portfolio_liquidity"
    __table_args__ = (
        CheckConstraint("status = 'not_applied'", name="liquidity_not_applied"),
        CheckConstraint("capacity_rao IS NULL AND impact_measured = false", name="impact_not_measured"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_liquidity_version"),
        nonnegative("quotes_checked"),
        nonnegative("quotes_matched"),
        nonnegative("quotes_unevaluated"),
        nonnegative("zero_impacts"),
        nonnegative("null_impacts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    quotes_checked: Mapped[int] = mapped_column(BigInteger)
    quotes_matched: Mapped[int] = mapped_column(BigInteger)
    quotes_unevaluated: Mapped[int] = mapped_column(BigInteger)
    zero_impacts: Mapped[int] = mapped_column(BigInteger)
    null_impacts: Mapped[int] = mapped_column(BigInteger)
    capacity_rao: Mapped[int | None] = mapped_column(BigInteger)
    impact_measured: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioRiskBudget(ResearchTables):
    """One refused risk budget. No approving decision is written."""

    __tablename__ = "portfolio_risk_budgets"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="budget_refused"),
        CheckConstraint("risk_budget IS NULL AND stop_distance IS NULL", name="budget_unset"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_risk_budgets_version"),
        nonnegative("configured_policies"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    configured_policies: Mapped[int] = mapped_column(BigInteger)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    risk_budget: Mapped[Decimal | None] = mapped_column(RATIO)
    stop_distance: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioRebalance(ResearchTables):
    """One unavailable rebalance. No trade is created."""

    __tablename__ = "portfolio_rebalances"
    __table_args__ = (
        CheckConstraint("state = 'unavailable'", name="rebalance_unavailable"),
        CheckConstraint("turnover IS NULL AND trade_count = 0", name="no_trade"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_rebalances_version"),
        nonnegative("prior_weights"),
        nonnegative("paper_accounts"),
        nonnegative("trade_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    prior_weights: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    trade_count: Mapped[int] = mapped_column(BigInteger)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioStress(ResearchTables):
    """One unobserved stress reading. A synthetic path is not a chain event."""

    __tablename__ = "portfolio_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_observed'", name="stress_not_observed"),
        CheckConstraint("observed_decline_rao IS NULL AND synthetic_as_chain = false", name="no_invented_scenario"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_stress_version"),
        nonnegative("historical_scenarios"),
        nonnegative("synthetic_scenarios"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    historical_scenarios: Mapped[int] = mapped_column(BigInteger)
    synthetic_scenarios: Mapped[int] = mapped_column(BigInteger)
    observed_decline_rao: Mapped[int | None] = mapped_column(BigInteger)
    synthetic_as_chain: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioValidation(ResearchTables):
    """One unscored validation. The holdout is not searched."""

    __tablename__ = "portfolio_validations"
    __table_args__ = (
        CheckConstraint("state = 'not_scored'", name="validation_not_scored"),
        CheckConstraint("cross_subnet = false AND holdout_searched = false", name="holdout_not_searched"),
        CheckConstraint("test_pnl_rao IS NULL", name="no_test_pnl"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_validations_version"),
        nonnegative("folds"),
        nonnegative("test_pnl_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    folds: Mapped[int] = mapped_column(BigInteger)
    test_pnl_rows: Mapped[int] = mapped_column(BigInteger)
    test_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioExperiment(ResearchTables):
    """One unopened paper portfolio. No account is created."""

    __tablename__ = "portfolio_experiments"
    __table_args__ = (
        CheckConstraint("state = 'not_opened'", name="experiment_not_opened"),
        CheckConstraint("cash_rao IS NULL AND paper_account_id IS NULL", name="no_balance"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_experiments_version"),
        nonnegative("paper_accounts"),
        nonnegative("journal_entries"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    cash_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PortfolioPolicyRequest(ResearchTables):
    """One refused allocation-policy promotion. No policy is activated."""

    __tablename__ = "portfolio_policy_requests"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="policy_refused"),
        CheckConstraint("activated = false", name="policy_not_activated"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_portfolio_policy_requests_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressDataset(ResearchTables):
    """One rejected stress window. A missing return stays empty."""

    __tablename__ = "stress_datasets"
    __table_args__ = (
        CheckConstraint("status = 'rejected'", name="stress_dataset_rejected"),
        CheckConstraint("filled_returns = 0 AND return_rao IS NULL", name="no_filled_return"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_datasets_version"),
        nonnegative("from_block"),
        nonnegative("to_block"),
        nonnegative("gap_blocks"),
        nonnegative("filled_returns"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    research_dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(Text)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    filled_returns: Mapped[int] = mapped_column(BigInteger)
    return_rao: Mapped[int | None] = mapped_column(BigInteger)
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TailRiskEstimate(ResearchTables):
    """One unevaluated tail-risk reading. VaR is not stored as a maximum loss."""

    __tablename__ = "tail_risk_estimates"
    __table_args__ = (
        CheckConstraint("status = 'NOT_EVALUATED'", name="tail_not_evaluated"),
        CheckConstraint("observations = 0", name="no_loss_sample"),
        CheckConstraint(
            "var_rao IS NULL AND expected_shortfall_rao IS NULL AND confidence_level IS NULL AND horizon IS NULL",
            name="estimates_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_tail_risk_estimates_version"),
        nonnegative("observations"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    observations: Mapped[int] = mapped_column(BigInteger)
    var_rao: Mapped[int | None] = mapped_column(BigInteger)
    expected_shortfall_rao: Mapped[int | None] = mapped_column(BigInteger)
    confidence_level: Mapped[Decimal | None] = mapped_column(RATIO)
    horizon: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressScenario(ResearchTables):
    """One unobserved scenario reading. A hypothetical path is not a chain event."""

    __tablename__ = "stress_scenarios"
    __table_args__ = (
        CheckConstraint("state = 'not_observed'", name="scenario_not_observed"),
        CheckConstraint("observed_decline_rao IS NULL AND hypothetical_as_chain = false", name="no_invented_decline"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_scenarios_version"),
        nonnegative("historical_scenarios"),
        nonnegative("hypothetical_scenarios"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    historical_scenarios: Mapped[int] = mapped_column(BigInteger)
    hypothetical_scenarios: Mapped[int] = mapped_column(BigInteger)
    observed_decline_rao: Mapped[int | None] = mapped_column(BigInteger)
    hypothetical_as_chain: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LiquidityCrisis(ResearchTables):
    """One unapplied liquidity-crisis reading. A stored impact of zero is not an exit cost."""

    __tablename__ = "liquidity_crisis"
    __table_args__ = (
        CheckConstraint("status = 'not_applied'", name="crisis_not_applied"),
        CheckConstraint("capacity_rao IS NULL AND impact_measured = false", name="capacity_empty"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_liquidity_crisis_version"),
        nonnegative("quotes_checked"),
        nonnegative("quotes_matched"),
        nonnegative("quotes_unevaluated"),
        nonnegative("zero_impacts"),
        nonnegative("null_impacts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    quotes_checked: Mapped[int] = mapped_column(BigInteger)
    quotes_matched: Mapped[int] = mapped_column(BigInteger)
    quotes_unevaluated: Mapped[int] = mapped_column(BigInteger)
    zero_impacts: Mapped[int] = mapped_column(BigInteger)
    null_impacts: Mapped[int] = mapped_column(BigInteger)
    capacity_rao: Mapped[int | None] = mapped_column(BigInteger)
    impact_measured: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ContagionReading(ResearchTables):
    """One unavailable contagion reading. A correlation is not a cause."""

    __tablename__ = "contagion_readings"
    __table_args__ = (
        CheckConstraint("status = 'unavailable'", name="contagion_unavailable"),
        CheckConstraint("tail_dependence IS NULL", name="no_tail_dependence"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_contagion_readings_version"),
        nonnegative("correlation_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    correlation_rows: Mapped[int] = mapped_column(BigInteger)
    tail_dependence: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressDrawdown(ResearchTables):
    """One insufficient drawdown reading. Run 82 is not a portfolio drawdown."""

    __tablename__ = "stress_drawdowns"
    __table_args__ = (
        CheckConstraint("status = 'INSUFFICIENT_DATA'", name="drawdown_insufficient"),
        CheckConstraint(
            "net_pnl_rao IS NULL AND drawdown_rao IS NULL AND volatility IS NULL "
            "AND high_water_rao IS NULL AND copied_run_id IS NULL",
            name="drawdown_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_drawdowns_version"),
        nonnegative("paper_accounts"),
        nonnegative("journal_entries"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    net_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    high_water_rao: Mapped[int | None] = mapped_column(BigInteger)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ProtectionReading(ResearchTables):
    """One untransitioned protection reading. Exposure is not increased."""

    __tablename__ = "protection_readings"
    __table_args__ = (
        CheckConstraint("state = 'not_transitioned'", name="protection_not_transitioned"),
        CheckConstraint("exposure_increased = false AND exposure_rao IS NULL", name="exposure_unchanged"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_protection_readings_version"),
        nonnegative("lifecycle_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    lifecycle_rows: Mapped[int] = mapped_column(BigInteger)
    exposure_increased: Mapped[bool] = mapped_column(Boolean)
    exposure_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressLink(ResearchTables):
    """One refused BTRS and BTPS link. No account is opened."""

    __tablename__ = "stress_links"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="link_refused"),
        CheckConstraint(
            "risk_budget IS NULL AND stop_distance IS NULL AND paper_account_id IS NULL",
            name="link_unset",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_links_version"),
        nonnegative("configured_policies"),
        nonnegative("approving_decisions"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    configured_policies: Mapped[int] = mapped_column(BigInteger)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    risk_budget: Mapped[Decimal | None] = mapped_column(RATIO)
    stop_distance: Mapped[Decimal | None] = mapped_column(RATIO)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressValidation(ResearchTables):
    """One unvalidated model reading. An implementation is not compared with itself."""

    __tablename__ = "stress_validations"
    __table_args__ = (
        CheckConstraint("status = 'not_validated'", name="validation_not_validated"),
        CheckConstraint("compared_to_self = false AND coverage IS NULL", name="no_self_comparison"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_validations_version"),
        nonnegative("stored_var_rows"),
        nonnegative("observations"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    stored_var_rows: Mapped[int] = mapped_column(BigInteger)
    observations: Mapped[int] = mapped_column(BigInteger)
    compared_to_self: Mapped[bool] = mapped_column(Boolean)
    coverage: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressRecovery(ResearchTables):
    """One unevaluated recovery reading. The archive job is not restarted."""

    __tablename__ = "stress_recoveries"
    __table_args__ = (
        CheckConstraint("recovery_time = 'NOT_EVALUATED'", name="recovery_not_evaluated"),
        CheckConstraint("fault_injected = false", name="no_fault_injection"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_recoveries_version"),
        nonnegative("job_id"),
        nonnegative("job_cursor"),
        nonnegative("checkpoint_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[int] = mapped_column(BigInteger)
    job_status: Mapped[str] = mapped_column(Text)
    checkpoint_rows: Mapped[int] = mapped_column(BigInteger)
    recovery_time: Mapped[str] = mapped_column(Text)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class StressPromotion(ResearchTables):
    """One refused risk-model promotion. A lower estimated loss does not activate a policy."""

    __tablename__ = "stress_promotions"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="promotion_refused"),
        CheckConstraint("activated = false AND estimated_loss_rao IS NULL", name="not_activated"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_stress_promotions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    estimated_loss_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeDataset(ResearchTables):
    """One rejected regime window. A missing label stays empty."""

    __tablename__ = "regime_datasets"
    __table_args__ = (
        CheckConstraint("status = 'rejected'", name="regime_dataset_rejected"),
        CheckConstraint(
            "filled_labels = 0 AND filled_returns = 0 AND regime_label IS NULL AND return_rao IS NULL",
            name="no_filled_regime",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_datasets_version"),
        nonnegative("from_block"),
        nonnegative("to_block"),
        nonnegative("gap_blocks"),
        nonnegative("filled_labels"),
        nonnegative("filled_returns"),
        nonnegative("regime_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    research_dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(Text)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    regime_rows: Mapped[int] = mapped_column(BigInteger)
    filled_labels: Mapped[int] = mapped_column(BigInteger)
    filled_returns: Mapped[int] = mapped_column(BigInteger)
    regime_label: Mapped[str | None] = mapped_column(Text)
    return_rao: Mapped[int | None] = mapped_column(BigInteger)
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeTaxonomy(ResearchTables):
    """One unapplied taxonomy. The stored labels stay the five regime names."""

    __tablename__ = "regime_taxonomies"
    __table_args__ = (
        CheckConstraint("status = 'not_applied'", name="taxonomy_not_applied"),
        CheckConstraint(
            "labels = 'bullish,bearish,sideways,high_volatility,uncertain'",
            name="stored_labels_only",
        ),
        CheckConstraint("mutually_exclusive = true AND added_labels = 0", name="no_added_label"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_taxonomies_version"),
        nonnegative("regime_rows"),
        nonnegative("added_labels"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    labels: Mapped[str] = mapped_column(Text)
    regime_rows: Mapped[int] = mapped_column(BigInteger)
    mutually_exclusive: Mapped[bool] = mapped_column(Boolean)
    added_labels: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeClassification(ResearchTables):
    """One unapplied classification. Confidence stays empty."""

    __tablename__ = "regime_classifications"
    __table_args__ = (
        CheckConstraint("status = 'not_applied'", name="classification_not_applied"),
        CheckConstraint(
            "confidence IS NULL AND clustering_specified = false AND hidden_markov_specified = false",
            name="confidence_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_classifications_version"),
        nonnegative("regime_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    baseline: Mapped[str] = mapped_column(Text)
    regime_rows: Mapped[int] = mapped_column(BigInteger)
    confidence: Mapped[Decimal | None] = mapped_column(RATIO)
    clustering_specified: Mapped[bool] = mapped_column(Boolean)
    hidden_markov_specified: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeTransition(ResearchTables):
    """One unobserved transition reading. No hysteresis length is stored."""

    __tablename__ = "regime_transitions"
    __table_args__ = (
        CheckConstraint("state = 'not_observed'", name="transition_not_observed"),
        CheckConstraint(
            "transition_probability IS NULL AND false_alarms IS NULL AND hysteresis IS NULL",
            name="transition_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_transitions_version"),
        nonnegative("regime_rows"),
        nonnegative("change_points"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    regime_rows: Mapped[int] = mapped_column(BigInteger)
    change_points: Mapped[int] = mapped_column(BigInteger)
    transition_probability: Mapped[Decimal | None] = mapped_column(RATIO)
    false_alarms: Mapped[int | None] = mapped_column(BigInteger)
    hysteresis: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeForecast(ResearchTables):
    """One unevaluated forecast. An in-sample label is not forecast skill."""

    __tablename__ = "regime_forecasts"
    __table_args__ = (
        CheckConstraint("status = 'NOT_EVALUATED'", name="forecast_not_evaluated"),
        CheckConstraint("horizon IS NULL AND probability IS NULL AND in_sample_is_skill = false", name="forecast_empty"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_forecasts_version"),
        nonnegative("regime_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    regime_rows: Mapped[int] = mapped_column(BigInteger)
    horizon: Mapped[str | None] = mapped_column(Text)
    probability: Mapped[Decimal | None] = mapped_column(RATIO)
    in_sample_is_skill: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeSuitability(ResearchTables):
    """One insufficient suitability reading. Run 82 is not a return by regime."""

    __tablename__ = "regime_suitability"
    __table_args__ = (
        CheckConstraint("status = 'INSUFFICIENT_DATA'", name="suitability_insufficient"),
        CheckConstraint(
            "net_pnl_rao IS NULL AND drawdown_rao IS NULL AND volatility IS NULL AND copied_run_id IS NULL",
            name="suitability_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_suitability_version"),
        nonnegative("paper_accounts"),
        nonnegative("journal_entries"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    net_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimePredictiveRisk(ResearchTables):
    """One unevaluated predictive-risk reading. BTRS is not bypassed."""

    __tablename__ = "regime_predictive_risk"
    __table_args__ = (
        CheckConstraint("status = 'NOT_EVALUATED'", name="predictive_not_evaluated"),
        CheckConstraint(
            "conditional_volatility IS NULL AND liquidity_probability IS NULL AND correlation_stress IS NULL AND btrs_bypass = false",
            name="predictive_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_predictive_risk_version"),
        nonnegative("stored_var_rows"),
        nonnegative("correlation_rows"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    stored_var_rows: Mapped[int] = mapped_column(BigInteger)
    correlation_rows: Mapped[int] = mapped_column(BigInteger)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    conditional_volatility: Mapped[Decimal | None] = mapped_column(RATIO)
    liquidity_probability: Mapped[Decimal | None] = mapped_column(RATIO)
    correlation_stress: Mapped[Decimal | None] = mapped_column(RATIO)
    btrs_bypass: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeAdaptation(ResearchTables):
    """One refused adaptation. Exposure is not increased."""

    __tablename__ = "regime_adaptations"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="adaptation_refused"),
        CheckConstraint("activated = false AND exposure_increased = false AND exposure_rao IS NULL", name="exposure_not_increased"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_adaptations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    exposure_increased: Mapped[bool] = mapped_column(Boolean)
    exposure_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeWalk(ResearchTables):
    """One unscored walk-forward reading. The holdout is not searched."""

    __tablename__ = "regime_walks"
    __table_args__ = (
        CheckConstraint("state = 'not_scored'", name="walk_not_scored"),
        CheckConstraint("test_pnl_rao IS NULL AND cross_subnet = false AND holdout_searched = false", name="holdout_untouched"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_walks_version"),
        nonnegative("accepted_datasets"),
        nonnegative("folds"),
        nonnegative("test_pnl_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    folds: Mapped[int] = mapped_column(BigInteger)
    test_pnl_rows: Mapped[int] = mapped_column(BigInteger)
    test_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeComparison(ResearchTables):
    """One uncompared champion reading. No account is opened."""

    __tablename__ = "regime_comparisons"
    __table_args__ = (
        CheckConstraint("state = 'not_compared'", name="comparison_not_compared"),
        CheckConstraint(
            "challenger_promoted = false AND paper_account_id IS NULL AND posted_rao IS NULL",
            name="no_challenger",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_comparisons_version"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    challenger_promoted: Mapped[bool] = mapped_column(Boolean)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    posted_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeModelLifecycle(ResearchTables):
    """One unregistered model lifecycle. No replacement is activated."""

    __tablename__ = "regime_model_lifecycles"
    __table_args__ = (
        CheckConstraint("state = 'not_registered'", name="lifecycle_not_registered"),
        CheckConstraint("code_hash_status IN ('unverifiable', 'stored')", name="code_hash_known"),
        CheckConstraint("retrained = false AND replacement_activated = false", name="no_replacement"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_model_lifecycles_version"),
        nonnegative("version_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    version_rows: Mapped[int] = mapped_column(BigInteger)
    code_hash_status: Mapped[str] = mapped_column(Text)
    retrained: Mapped[bool] = mapped_column(Boolean)
    replacement_activated: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RegimeCertification(ResearchTables):
    """One failed certification reading. Live execution stays unauthorized."""

    __tablename__ = "regime_certifications"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="regime_certification_fail"),
        CheckConstraint("governance_present = false", name="governance_absent"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_regime_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCampaign(ResearchTables):
    """One unauthorized campaign. No budget is stored and no job is started."""

    __tablename__ = "research_campaigns"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="campaign_not_authorized"),
        CheckConstraint("authorized = false AND started = false AND governance_present = false", name="campaign_not_started"),
        CheckConstraint(
            "budget_trials IS NULL AND memory_bytes IS NULL AND timeout_seconds IS NULL",
            name="budget_unset",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_campaigns_version"),
        nonnegative("from_block"),
        nonnegative("to_block"),
        nonnegative("gap_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    research_dataset_id: Mapped[int] = mapped_column(ForeignKey("btbs.research_datasets.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    authorized: Mapped[bool] = mapped_column(Boolean)
    started: Mapped[bool] = mapped_column(Boolean)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    from_block: Mapped[int] = mapped_column(BigInteger)
    to_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    budget_trials: Mapped[int | None] = mapped_column(BigInteger)
    memory_bytes: Mapped[int | None] = mapped_column(BigInteger)
    timeout_seconds: Mapped[int | None] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchHypothesisRegistry(ResearchTables):
    """One unregistered hypothesis reading. The four templates are not bound."""

    __tablename__ = "research_hypothesis_registries"
    __table_args__ = (
        CheckConstraint("state = 'not_registered'", name="hypothesis_not_registered"),
        CheckConstraint(
            "template_names = 'hold_tao,buy_and_hold,momentum,mean_reversion'",
            name="templates_known",
        ),
        CheckConstraint(
            "stored_hypotheses = 0 AND bound_hypotheses = 0 AND generated_hypotheses = 0 AND duplicate_rows = 0",
            name="none_bound",
        ),
        CheckConstraint("approvals = 0 AND trading_authority = false", name="no_trading_authority"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_hypothesis_registries_version"),
        nonnegative("template_count"),
        nonnegative("stored_hypotheses"),
        nonnegative("bound_hypotheses"),
        nonnegative("generated_hypotheses"),
        nonnegative("duplicate_rows"),
        nonnegative("approvals"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    template_names: Mapped[str] = mapped_column(Text)
    template_count: Mapped[int] = mapped_column(BigInteger)
    stored_hypotheses: Mapped[int] = mapped_column(BigInteger)
    bound_hypotheses: Mapped[int] = mapped_column(BigInteger)
    generated_hypotheses: Mapped[int] = mapped_column(BigInteger)
    duplicate_rows: Mapped[int] = mapped_column(BigInteger)
    approvals: Mapped[int] = mapped_column(BigInteger)
    trading_authority: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchWorkflow(ResearchTables):
    """One unscheduled workflow. No dependency job is inserted."""

    __tablename__ = "research_workflows"
    __table_args__ = (
        CheckConstraint("state = 'not_scheduled'", name="workflow_not_scheduled"),
        CheckConstraint(
            "steps = 'data_readiness,dataset,features,candidate,search,backtest,walk_forward,statistics,liquidity,portfolio,artifacts,review'",
            name="steps_known",
        ),
        CheckConstraint("scheduled_jobs = 0", name="no_job_inserted"),
        CheckConstraint(
            "dataset_constructed = false AND search_run = false AND backtest_started = false AND walk_forward_run = false",
            name="steps_not_run",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_workflows_version"),
        nonnegative("scheduled_jobs"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    steps: Mapped[str] = mapped_column(Text)
    scheduled_jobs: Mapped[int] = mapped_column(BigInteger)
    dataset_constructed: Mapped[bool] = mapped_column(Boolean)
    search_run: Mapped[bool] = mapped_column(Boolean)
    backtest_started: Mapped[bool] = mapped_column(Boolean)
    walk_forward_run: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchBudget(ResearchTables):
    """One unbudgeted resource reading. No limit or spend is stored."""

    __tablename__ = "research_budgets"
    __table_args__ = (
        CheckConstraint("state = 'not_budgeted'", name="budget_not_budgeted"),
        CheckConstraint(
            "experiment_limit IS NULL AND concurrency IS NULL AND memory_bytes IS NULL "
            "AND storage_bytes IS NULL AND timeout_seconds IS NULL AND spent_trials IS NULL",
            name="limits_unset",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_budgets_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    experiment_limit: Mapped[int | None] = mapped_column(BigInteger)
    concurrency: Mapped[int | None] = mapped_column(BigInteger)
    memory_bytes: Mapped[int | None] = mapped_column(BigInteger)
    storage_bytes: Mapped[int | None] = mapped_column(BigInteger)
    timeout_seconds: Mapped[int | None] = mapped_column(BigInteger)
    spent_trials: Mapped[int | None] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchExperiment(ResearchTables):
    """One unrun experiment reading. Run 82 is not copied."""

    __tablename__ = "research_experiments"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="experiment_not_run"),
        CheckConstraint("trials = 0 AND copied_run_id IS NULL AND test_pnl_rao IS NULL", name="no_copied_result"),
        CheckConstraint("search_invoked = false AND engine_added = false", name="existing_engine_unused"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_experiments_version"),
        nonnegative("trials"),
        nonnegative("run_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    trials: Mapped[int] = mapped_column(BigInteger)
    run_count: Mapped[int] = mapped_column(BigInteger)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    test_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    search_invoked: Mapped[bool] = mapped_column(Boolean)
    engine_added: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchStatistic(ResearchTables):
    """One unevaluated statistical reading. No significance is stored."""

    __tablename__ = "research_statistics"
    __table_args__ = (
        CheckConstraint("state = 'not_evaluated'", name="statistics_not_evaluated"),
        CheckConstraint(
            "accepted_datasets = 0 AND holdout_searched = false AND cross_subnet = false",
            name="holdout_untouched",
        ),
        CheckConstraint("significance IS NULL AND multiple_testing_applied = false", name="no_significance"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_statistics_version"),
        nonnegative("accepted_datasets"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    significance: Mapped[Decimal | None] = mapped_column(RATIO)
    multiple_testing_applied: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchPriority(ResearchTables):
    """One unprioritized reading. Information gain stays empty."""

    __tablename__ = "research_priorities"
    __table_args__ = (
        CheckConstraint("state = 'not_prioritized'", name="priority_not_prioritized"),
        CheckConstraint("information_gain IS NULL", name="gain_unset"),
        CheckConstraint("overrides_validation = false AND overrides_budget = false", name="limits_unchanged"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_priorities_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    information_gain: Mapped[Decimal | None] = mapped_column(RATIO)
    overrides_validation: Mapped[bool] = mapped_column(Boolean)
    overrides_budget: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCandidate(ResearchTables):
    """One ineligible candidate. No confidence is stored."""

    __tablename__ = "research_candidates"
    __table_args__ = (
        CheckConstraint("state = 'ineligible'", name="candidate_ineligible"),
        CheckConstraint(
            "test_pnl_rao IS NULL AND drawdown_rao IS NULL AND cost_rao IS NULL AND liquidity_rao IS NULL "
            "AND turnover IS NULL AND regime_robustness IS NULL AND confidence IS NULL",
            name="candidate_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_candidates_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    test_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    cost_rao: Mapped[int | None] = mapped_column(BigInteger)
    liquidity_rao: Mapped[int | None] = mapped_column(BigInteger)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    regime_robustness: Mapped[Decimal | None] = mapped_column(RATIO)
    confidence: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchChampion(ResearchTables):
    """One uncompared champion reading. No account is opened."""

    __tablename__ = "research_champions"
    __table_args__ = (
        CheckConstraint("state = 'not_compared'", name="champion_not_compared"),
        CheckConstraint(
            "challenger_promoted = false AND paper_account_id IS NULL AND posted_rao IS NULL",
            name="no_challenger",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_champions_version"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    challenger_promoted: Mapped[bool] = mapped_column(Boolean)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    posted_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchReproduction(ResearchTables):
    """One unreproduced reading. A code hash of 0 is not a replay."""

    __tablename__ = "research_reproductions"
    __table_args__ = (
        CheckConstraint("state = 'not_reproduced'", name="reproduction_not_reproduced"),
        CheckConstraint("code_hash_status = 'unverifiable'", name="hash_unverifiable"),
        CheckConstraint("replayed = false AND source_revision IS NULL", name="no_replay"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_reproductions_version"),
        nonnegative("version_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    version_rows: Mapped[int] = mapped_column(BigInteger)
    code_hash_status: Mapped[str] = mapped_column(Text)
    replayed: Mapped[bool] = mapped_column(Boolean)
    source_revision: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchPromotion(ResearchTables):
    """One refused promotion. The Mission 16 decision stays FAIL."""

    __tablename__ = "research_promotions"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="promotion_refused"),
        CheckConstraint("governance_present = false AND activated = false AND approving_decisions = 0", name="not_activated"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_promotions_version"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchRecovery(ResearchTables):
    """One unevaluated recovery reading. No fault is injected."""

    __tablename__ = "research_recoveries"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="recovery_not_evaluated"),
        CheckConstraint("recovery_time = 'NOT_EVALUATED'", name="time_not_evaluated"),
        CheckConstraint("fault_injected = false AND worker_stopped = false", name="no_fault"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_recoveries_version"),
        nonnegative("checkpoint_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    checkpoint_rows: Mapped[int] = mapped_column(BigInteger)
    recovery_time: Mapped[str] = mapped_column(Text)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    worker_stopped: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperRelease(ResearchTables):
    """One rejected paper release. No package is built and capital stays empty."""

    __tablename__ = "paper_releases"
    __table_args__ = (
        CheckConstraint("state = 'REJECTED'", name="release_rejected"),
        CheckConstraint(
            "packaged = false AND source_revision IS NULL AND code_hash_status = 'unverifiable'",
            name="package_absent",
        ),
        CheckConstraint("campaign_rows = 0 AND governance_present = false", name="release_unauthorized"),
        CheckConstraint("virtual_capital_rao IS NULL AND exposure_rao IS NULL", name="capital_unset"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_releases_version"),
        nonnegative("campaign_rows"),
        nonnegative("version_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    packaged: Mapped[bool] = mapped_column(Boolean)
    source_revision: Mapped[str | None] = mapped_column(Text)
    code_hash_status: Mapped[str] = mapped_column(Text)
    version_rows: Mapped[int] = mapped_column(BigInteger)
    campaign_rows: Mapped[int] = mapped_column(BigInteger)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    virtual_capital_rao: Mapped[int | None] = mapped_column(BigInteger)
    exposure_rao: Mapped[int | None] = mapped_column(BigInteger)
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseEvidence(ResearchTables):
    """One ineligible release-evidence reading. Run 82 is not copied."""

    __tablename__ = "paper_release_evidence"
    __table_args__ = (
        CheckConstraint("state = 'ineligible'", name="evidence_ineligible"),
        CheckConstraint(
            "accepted_datasets = 0 AND holdout_searched = false AND cross_subnet = false",
            name="holdout_untouched",
        ),
        CheckConstraint("significance IS NULL AND copied_run_id IS NULL AND test_pnl_rao IS NULL", name="no_copied_run"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_evidence_version"),
        nonnegative("accepted_datasets"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    significance: Mapped[Decimal | None] = mapped_column(RATIO)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    test_pnl_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseApproval(ResearchTables):
    """One refused release approval. Research does not approve its own release."""

    __tablename__ = "paper_release_approvals"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="approval_refused"),
        CheckConstraint("governance_present = false AND activated = false AND approving_decisions = 0", name="not_activated"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_approvals_version"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleasePreflight(ResearchTables):
    """One failed preflight. No worker is started."""

    __tablename__ = "paper_release_preflights"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="preflight_fail"),
        CheckConstraint("runtime_reaches_493 = false AND worker_started = false", name="preflight_closed"),
        CheckConstraint("code_hash_status = 'unverifiable'", name="hash_unverifiable"),
        CheckConstraint("job_status = 'paused'", name="archive_paused"),
        CheckConstraint("gap_blocks > 0 AND lag_blocks > 0", name="gaps_present"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_preflights_version"),
        nonnegative("gap_blocks"),
        nonnegative("gap_after_block"),
        nonnegative("lag_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    runtime_reaches_493: Mapped[bool] = mapped_column(Boolean)
    lag_blocks: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    code_hash_status: Mapped[str] = mapped_column(Text)
    worker_started: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseShadow(ResearchTables):
    """One unopened shadow deployment. No account is opened."""

    __tablename__ = "paper_release_shadows"
    __table_args__ = (
        CheckConstraint("state = 'not_opened'", name="shadow_not_opened"),
        CheckConstraint(
            "paper_accounts = 0 AND journal_entries = 0 AND paper_account_id IS NULL AND active_changed = false AND virtual_capital_rao IS NULL",
            name="book_unchanged",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_shadows_version"),
        nonnegative("paper_accounts"),
        nonnegative("journal_entries"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    active_changed: Mapped[bool] = mapped_column(Boolean)
    virtual_capital_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseCanary(ResearchTables):
    """One refused canary. Capital stays empty and no account is opened."""

    __tablename__ = "paper_release_canaries"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="canary_refused"),
        CheckConstraint(
            "canary_approved = false AND activated = false AND governance_present = false",
            name="canary_not_approved",
        ),
        CheckConstraint(
            "virtual_capital_rao IS NULL AND exposure_rao IS NULL AND paper_account_id IS NULL",
            name="canary_unset",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_canaries_version"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    canary_approved: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    virtual_capital_rao: Mapped[int | None] = mapped_column(BigInteger)
    exposure_rao: Mapped[int | None] = mapped_column(BigInteger)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseActivation(ResearchTables):
    """One refused activation. The release stays rejected and no account is opened."""

    __tablename__ = "paper_release_activations"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="activation_refused"),
        CheckConstraint(
            "release_state = 'REJECTED' AND preflight_state = 'FAIL' AND governance_present = false "
            "AND activated = false AND paper_account_id IS NULL",
            name="activation_closed",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_activations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    release_state: Mapped[str] = mapped_column(Text)
    preflight_state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    activated: Mapped[bool] = mapped_column(Boolean)
    paper_account_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseValidation(ResearchTables):
    """One unevaluated continuous reading. Run 82 is not drift."""

    __tablename__ = "paper_release_validations"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="validation_not_evaluated"),
        CheckConstraint(
            "active_releases = 0 AND journal_entries = 0 AND drift IS NULL AND copied_run_id IS NULL",
            name="validation_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_validations_version"),
        nonnegative("active_releases"),
        nonnegative("journal_entries"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    active_releases: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    drift: Mapped[Decimal | None] = mapped_column(RATIO)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseSuspension(ResearchTables):
    """One untransitioned suspension. No release is restored."""

    __tablename__ = "paper_release_suspensions"
    __table_args__ = (
        CheckConstraint("state = 'not_transitioned'", name="suspension_not_transitioned"),
        CheckConstraint(
            "active_releases = 0 AND approved_releases = 0 AND restored = false "
            "AND restored_release_id IS NULL AND governance_present = false",
            name="nothing_restored",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_suspensions_version"),
        nonnegative("active_releases"),
        nonnegative("approved_releases"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    active_releases: Mapped[int] = mapped_column(BigInteger)
    approved_releases: Mapped[int] = mapped_column(BigInteger)
    restored: Mapped[bool] = mapped_column(Boolean)
    restored_release_id: Mapped[int | None] = mapped_column(BigInteger)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseLifecycle(ResearchTables):
    """One rejected lifecycle. The other release states are not written."""

    __tablename__ = "paper_release_lifecycles"
    __table_args__ = (
        CheckConstraint("state = 'REJECTED'", name="lifecycle_rejected"),
        CheckConstraint("other_states_written = false", name="other_states_unwritten"),
        CheckConstraint(
            "unwritten = 'DRAFT,PACKAGED,VERIFIED,APPROVED,SHADOW,CANARY,ACTIVE_PAPER,SUSPENDED,ROLLED_BACK,REVOKED,EXPIRED'",
            name="unwritten_known",
        ),
        CheckConstraint("job_status = 'paused'", name="archive_paused"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_lifecycles_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    other_states_written: Mapped[bool] = mapped_column(Boolean)
    unwritten: Mapped[str] = mapped_column(Text)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseReliability(ResearchTables):
    """One unevaluated reliability reading. No fault is injected."""

    __tablename__ = "paper_release_reliabilities"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="reliability_not_evaluated"),
        CheckConstraint("recovery_time = 'NOT_EVALUATED'", name="time_not_evaluated"),
        CheckConstraint("fault_injected = false AND worker_stopped = false", name="no_fault"),
        CheckConstraint("job_status = 'paused'", name="archive_paused"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_reliabilities_version"),
        nonnegative("checkpoint_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    checkpoint_rows: Mapped[int] = mapped_column(BigInteger)
    recovery_time: Mapped[str] = mapped_column(Text)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    worker_stopped: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PaperReleaseSecurity(ResearchTables):
    """One failed release security reading. A clear scan does not authorize live trading."""

    __tablename__ = "paper_release_securities"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="security_fail"),
        CheckConstraint(
            "isolation_clear = true AND governance_present = false AND decision_state = 'FAIL'",
            name="scan_clear_decision_fail",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_paper_release_securities_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    isolation_clear: Mapped[bool] = mapped_column(Boolean)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    decision_state: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningOutcome(ResearchTables):
    """One unreconciled paper outcome. Empty times are not a fill."""

    __tablename__ = "learning_outcomes"
    __table_args__ = (
        CheckConstraint("state = 'unreconciled'", name="outcome_unreconciled"),
        CheckConstraint(
            "paper_accounts = 0 AND journal_entries = 0 AND paper_fills = 0 AND paper_legs = 0 "
            "AND validated_signals = 0 AND probability_signals = 0",
            name="no_paper_outcome",
        ),
        CheckConstraint(
            "event_time IS NULL AND observation_time IS NULL AND availability_time IS NULL",
            name="times_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_outcomes_version"),
        nonnegative("paper_accounts"),
        nonnegative("journal_entries"),
        nonnegative("paper_fills"),
        nonnegative("paper_legs"),
        nonnegative("unvalidated_signals"),
        nonnegative("validated_signals"),
        nonnegative("probability_signals"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    paper_fills: Mapped[int] = mapped_column(BigInteger)
    paper_legs: Mapped[int] = mapped_column(BigInteger)
    unvalidated_signals: Mapped[int] = mapped_column(BigInteger)
    validated_signals: Mapped[int] = mapped_column(BigInteger)
    probability_signals: Mapped[int] = mapped_column(BigInteger)
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observation_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    availability_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningAttribution(ResearchTables):
    """One unattributed reading. An empty journal stores no component."""

    __tablename__ = "learning_attributions"
    __table_args__ = (
        CheckConstraint("state = 'not_attributed'", name="attribution_empty"),
        CheckConstraint(
            "journal_entries = 0 AND regime_rows = 0 AND copied_run_id IS NULL "
            "AND strategy_return_rao IS NULL AND subnet_return_rao IS NULL AND regime_return_rao IS NULL "
            "AND allocation_return_rao IS NULL AND cost_rao IS NULL AND turnover IS NULL "
            "AND risk_contribution IS NULL AND drawdown_rao IS NULL AND liquidity_constraint_rao IS NULL "
            "AND interaction_rao IS NULL AND uncertainty IS NULL",
            name="components_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_attributions_version"),
        nonnegative("journal_entries"),
        nonnegative("regime_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    journal_entries: Mapped[int] = mapped_column(BigInteger)
    regime_rows: Mapped[int] = mapped_column(BigInteger)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    strategy_return_rao: Mapped[int | None] = mapped_column(BigInteger)
    subnet_return_rao: Mapped[int | None] = mapped_column(BigInteger)
    regime_return_rao: Mapped[int | None] = mapped_column(BigInteger)
    allocation_return_rao: Mapped[int | None] = mapped_column(BigInteger)
    cost_rao: Mapped[int | None] = mapped_column(BigInteger)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    risk_contribution: Mapped[Decimal | None] = mapped_column(RATIO)
    drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    liquidity_constraint_rao: Mapped[int | None] = mapped_column(BigInteger)
    interaction_rao: Mapped[int | None] = mapped_column(BigInteger)
    uncertainty: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningGap(ResearchTables):
    """One uncompared research-to-paper gap. Run 82 is not a paper observation."""

    __tablename__ = "learning_gaps"
    __table_args__ = (
        CheckConstraint("state = 'not_compared'", name="gap_not_compared"),
        CheckConstraint(
            "paper_observations = 0 AND copied_run_id IS NULL AND uncertainty IS NULL "
            "AND execution_quality_claimed = false AND measured = false",
            name="gap_unmeasured",
        ),
        CheckConstraint(
            "dimensions = 'backtest,paper,signal_timing,availability,fills,costs,liquidity,sizing,risk,regime,runtime,uncertainty'",
            name="dimensions_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_gaps_version"),
        nonnegative("paper_observations"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_observations: Mapped[int] = mapped_column(BigInteger)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    uncertainty: Mapped[Decimal | None] = mapped_column(RATIO)
    execution_quality_claimed: Mapped[bool] = mapped_column(Boolean)
    measured: Mapped[bool] = mapped_column(Boolean)
    dimensions: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningCalibration(ResearchTables):
    """One unevaluated calibration. A score is not a probability."""

    __tablename__ = "learning_calibrations"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="calibration_not_evaluated"),
        CheckConstraint(
            "outcome_rows = 0 AND probability_signals = 0 AND hit_rate IS NULL "
            "AND horizon IS NULL AND calibration_error IS NULL AND discrimination IS NULL",
            name="calibration_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_calibrations_version"),
        nonnegative("outcome_rows"),
        nonnegative("probability_signals"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    outcome_rows: Mapped[int] = mapped_column(BigInteger)
    probability_signals: Mapped[int] = mapped_column(BigInteger)
    hit_rate: Mapped[Decimal | None] = mapped_column(RATIO)
    horizon: Mapped[str | None] = mapped_column(Text)
    calibration_error: Mapped[Decimal | None] = mapped_column(RATIO)
    discrimination: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningCost(ResearchTables):
    """One uncalibrated cost reading. A stored zero is not learned price impact."""

    __tablename__ = "learning_costs"
    __table_args__ = (
        CheckConstraint("state = 'not_calibrated'", name="cost_not_calibrated"),
        CheckConstraint(
            "quote_rows = 6 AND null_impacts = 1 AND zero_impacts = 5 "
            "AND learned_impact IS NULL AND calibrated_fills = 0",
            name="zero_not_learned",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_costs_version"),
        nonnegative("quote_rows"),
        nonnegative("null_impacts"),
        nonnegative("zero_impacts"),
        nonnegative("calibrated_fills"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    quote_rows: Mapped[int] = mapped_column(BigInteger)
    null_impacts: Mapped[int] = mapped_column(BigInteger)
    zero_impacts: Mapped[int] = mapped_column(BigInteger)
    learned_impact: Mapped[Decimal | None] = mapped_column(RATIO)
    calibrated_fills: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningDegradation(ResearchTables):
    """One unevaluated degradation reading. The safety reading stays the Mission 16 decision."""

    __tablename__ = "learning_degradations"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="degradation_not_evaluated"),
        CheckConstraint(
            "drift_rows = 0 AND closed_trades = 0 AND sequential_statistic IS NULL "
            "AND false_alarm_rate IS NULL AND safety_state = 'FAIL'",
            name="no_statistical_claim",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_degradations_version"),
        nonnegative("drift_rows"),
        nonnegative("closed_trades"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    drift_rows: Mapped[int] = mapped_column(BigInteger)
    closed_trades: Mapped[int] = mapped_column(BigInteger)
    sequential_statistic: Mapped[Decimal | None] = mapped_column(RATIO)
    false_alarm_rate: Mapped[Decimal | None] = mapped_column(RATIO)
    safety_state: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningFeedback(ResearchTables):
    """One unauthorized research feedback row. The templates stay unbound."""

    __tablename__ = "learning_feedback"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="feedback_not_authorized"),
        CheckConstraint(
            "campaign_rows = 0 AND bound_hypotheses = 0 AND budget_rows = 0 "
            "AND generated_from_paper = false AND authorized = false AND spent_trials IS NULL",
            name="no_generated_hypothesis",
        ),
        CheckConstraint(
            "templates = 'hold_tao,buy_and_hold,momentum,mean_reversion'",
            name="templates_known",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_feedback_version"),
        nonnegative("campaign_rows"),
        nonnegative("bound_hypotheses"),
        nonnegative("budget_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    campaign_rows: Mapped[int] = mapped_column(BigInteger)
    bound_hypotheses: Mapped[int] = mapped_column(BigInteger)
    budget_rows: Mapped[int] = mapped_column(BigInteger)
    generated_from_paper: Mapped[bool] = mapped_column(Boolean)
    authorized: Mapped[bool] = mapped_column(Boolean)
    spent_trials: Mapped[int | None] = mapped_column(BigInteger)
    templates: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningSafeguard(ResearchTables):
    """One sealed safeguard. The gapped window is not an untouched holdout."""

    __tablename__ = "learning_safeguards"
    __table_args__ = (
        CheckConstraint("state = 'sealed'", name="safeguard_sealed"),
        CheckConstraint(
            "holdout_searched = false AND cross_subnet = false AND significance IS NULL "
            "AND paper_period_reused = false AND accepted_datasets = 0 AND trials = 0",
            name="holdout_untouched",
        ),
        CheckConstraint("gap_blocks > 0", name="gap_present"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_safeguards_version"),
        nonnegative("gap_blocks"),
        nonnegative("gap_after_block"),
        nonnegative("accepted_datasets"),
        nonnegative("trials"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    significance: Mapped[Decimal | None] = mapped_column(RATIO)
    paper_period_reused: Mapped[bool] = mapped_column(Boolean)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    trials: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningPortfolio(ResearchTables):
    """One unevaluated portfolio reading. Virtual capital stays empty."""

    __tablename__ = "learning_portfolios"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="portfolio_not_evaluated"),
        CheckConstraint(
            "correlation_rows = 0 AND covariance IS NULL AND diversification IS NULL "
            "AND concentration IS NULL AND turnover IS NULL AND tail_loss_rao IS NULL "
            "AND utility IS NULL AND virtual_capital_rao IS NULL",
            name="portfolio_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_portfolios_version"),
        nonnegative("correlation_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    correlation_rows: Mapped[int] = mapped_column(BigInteger)
    covariance: Mapped[Decimal | None] = mapped_column(RATIO)
    diversification: Mapped[Decimal | None] = mapped_column(RATIO)
    concentration: Mapped[Decimal | None] = mapped_column(RATIO)
    turnover: Mapped[Decimal | None] = mapped_column(RATIO)
    tail_loss_rao: Mapped[int | None] = mapped_column(BigInteger)
    utility: Mapped[Decimal | None] = mapped_column(RATIO)
    virtual_capital_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningLifecycle(ResearchTables):
    """One unrecommended lifecycle. The seven recommendation names are not written."""

    __tablename__ = "learning_lifecycles"
    __table_args__ = (
        CheckConstraint("state = 'not_recommended'", name="lifecycle_not_recommended"),
        CheckConstraint("recommendations_written = false AND approving_decisions = 0", name="no_recommendation"),
        CheckConstraint(
            "unwritten = 'RETAIN,WATCH,REVIEW,REDUCE,SUSPEND,RETIREMENT_REVIEW,RETIRE'",
            name="recommendations_unwritten",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_lifecycles_version"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    recommendations_written: Mapped[bool] = mapped_column(Boolean)
    unwritten: Mapped[str] = mapped_column(Text)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningChallenger(ResearchTables):
    """One uncompared champion–challenger reading. No champion is replaced."""

    __tablename__ = "learning_challengers"
    __table_args__ = (
        CheckConstraint("state = 'not_compared'", name="challenger_not_compared"),
        CheckConstraint(
            "champion_frozen = false AND challenger_proposed = false AND promoted = false "
            "AND champion_rows = 0 AND comparison_rows = 0 AND copied_run_id IS NULL "
            "AND virtual_capital_rao IS NULL",
            name="no_replacement",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_challengers_version"),
        nonnegative("champion_rows"),
        nonnegative("comparison_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    champion_frozen: Mapped[bool] = mapped_column(Boolean)
    challenger_proposed: Mapped[bool] = mapped_column(Boolean)
    promoted: Mapped[bool] = mapped_column(Boolean)
    champion_rows: Mapped[int] = mapped_column(BigInteger)
    comparison_rows: Mapped[int] = mapped_column(BigInteger)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    virtual_capital_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class LearningGovernance(ResearchTables):
    """One failed learning governance reading. Learning does not authorize a release."""

    __tablename__ = "learning_governance"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="governance_fail"),
        CheckConstraint(
            "isolation_clear = true AND governance_present = false AND decision_state = 'FAIL' "
            "AND release_state = 'REJECTED' AND authorizes_release = false",
            name="learning_does_not_authorize",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_learning_governance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    isolation_clear: Mapped[bool] = mapped_column(Boolean)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    decision_state: Mapped[str] = mapped_column(Text)
    release_state: Mapped[str] = mapped_column(Text)
    authorizes_release: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentContract(ResearchTables):
    """One uncontracted agent reading. Every named role abstains."""

    __tablename__ = "agent_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "roles = 'coordinator,provenance,research,validation,adversarial,portfolio,risk,aggregation,decision' "
            "AND role_count = 9 AND abstained = true AND authority IS NULL AND tools_granted = false",
            name="roles_abstain",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_contracts_version"),
        nonnegative("role_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    roles: Mapped[str] = mapped_column(Text)
    role_count: Mapped[int] = mapped_column(BigInteger)
    abstained: Mapped[bool] = mapped_column(Boolean)
    authority: Mapped[str | None] = mapped_column(Text)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentCoordinator(ResearchTables):
    """One unscheduled coordinator. No privilege is escalated."""

    __tablename__ = "agent_coordinators"
    __table_args__ = (
        CheckConstraint("state = 'not_scheduled'", name="coordinator_not_scheduled"),
        CheckConstraint(
            "tasks = 0 AND graph_edges = 0 AND scheduled_jobs = 0 AND privilege_escalated = false",
            name="no_task_graph",
        ),
        CheckConstraint("job_status = 'paused'", name="archive_paused"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_coordinators_version"),
        nonnegative("tasks"),
        nonnegative("graph_edges"),
        nonnegative("scheduled_jobs"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    tasks: Mapped[int] = mapped_column(BigInteger)
    graph_edges: Mapped[int] = mapped_column(BigInteger)
    scheduled_jobs: Mapped[int] = mapped_column(BigInteger)
    privilege_escalated: Mapped[bool] = mapped_column(Boolean)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentProvenance(ResearchTables):
    """One unverified provenance reading. The gap is the stored reason."""

    __tablename__ = "agent_provenance"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="provenance_unverified"),
        CheckConstraint(
            "spec_494_blocks = 0 AND observations = 0 AND fabricated = false "
            "AND event_time IS NULL AND observation_time IS NULL AND availability_time IS NULL",
            name="no_fabricated_observation",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_provenance_version"),
        nonnegative("gap_blocks"),
        nonnegative("spec_494_blocks"),
        nonnegative("observations"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    spec_494_blocks: Mapped[int] = mapped_column(BigInteger)
    observations: Mapped[int] = mapped_column(BigInteger)
    fabricated: Mapped[bool] = mapped_column(Boolean)
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observation_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    availability_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentResearch(ResearchTables):
    """One unauthorized research agent. The templates stay unbound."""

    __tablename__ = "agent_research"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="research_not_authorized"),
        CheckConstraint(
            "templates = 'hold_tao,buy_and_hold,momentum,mean_reversion' "
            "AND campaigns = 0 AND bound_hypotheses = 0 AND authorized = false",
            name="templates_unbound",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_research_version"),
        nonnegative("campaigns"),
        nonnegative("bound_hypotheses"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    templates: Mapped[str] = mapped_column(Text)
    campaigns: Mapped[int] = mapped_column(BigInteger)
    bound_hypotheses: Mapped[int] = mapped_column(BigInteger)
    authorized: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentValidation(ResearchTables):
    """One unevaluated validation. The holdout stays unsearched."""

    __tablename__ = "agent_validations"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="validation_not_evaluated"),
        CheckConstraint(
            "holdout_searched = false AND cross_subnet = false AND significance IS NULL "
            "AND copied_run_id IS NULL AND copied_conclusion = false AND accepted_datasets = 0",
            name="holdout_untouched",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_validations_version"),
        nonnegative("accepted_datasets"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    significance: Mapped[Decimal | None] = mapped_column(RATIO)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    copied_conclusion: Mapped[bool] = mapped_column(Boolean)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentAdversarial(ResearchTables):
    """One abstention. The gap, the empty paper outcome, and the rejected release stay."""

    __tablename__ = "agent_adversarial"
    __table_args__ = (
        CheckConstraint("state = 'abstained'", name="adversarial_abstained"),
        CheckConstraint(
            "findings_removed = 0 AND paper_accounts = 0 AND paper_entries = 0 AND release_state = 'REJECTED'",
            name="findings_kept",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_adversarial_version"),
        nonnegative("findings_removed"),
        nonnegative("paper_accounts"),
        nonnegative("paper_entries"),
        nonnegative("gap_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    release_id: Mapped[int] = mapped_column(ForeignKey("btbs.paper_releases.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    paper_entries: Mapped[int] = mapped_column(BigInteger)
    release_state: Mapped[str] = mapped_column(Text)
    findings_removed: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentRiskReview(ResearchTables):
    """One unevaluated portfolio and risk review. BTRS stays authoritative."""

    __tablename__ = "agent_risk_reviews"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="risk_not_evaluated"),
        CheckConstraint(
            "correlation_rows = 0 AND virtual_capital_rao IS NULL AND risk_decisions = 0 "
            "AND approving_decisions = 0 AND wrote_approve = false",
            name="btrs_stays_authoritative",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_risk_reviews_version"),
        nonnegative("correlation_rows"),
        nonnegative("risk_decisions"),
        nonnegative("approving_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    correlation_rows: Mapped[int] = mapped_column(BigInteger)
    virtual_capital_rao: Mapped[Decimal | None] = mapped_column(RAO)
    risk_decisions: Mapped[int] = mapped_column(BigInteger)
    approving_decisions: Mapped[int] = mapped_column(BigInteger)
    wrote_approve: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentAggregation(ResearchTables):
    """One unresolved aggregation. Agreement is not stored as proof."""

    __tablename__ = "agent_aggregations"
    __table_args__ = (
        CheckConstraint("state = 'unresolved'", name="aggregation_unresolved"),
        CheckConstraint(
            "confidence IS NULL AND agreement_is_proof = false "
            "AND decision_state = 'FAIL' AND release_state = 'REJECTED'",
            name="conflicts_stay_separate",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_aggregations_version"),
        nonnegative("gap_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    confidence: Mapped[Decimal | None] = mapped_column(RATIO)
    agreement_is_proof: Mapped[bool] = mapped_column(Boolean)
    decision_state: Mapped[str] = mapped_column(Text)
    release_state: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentDecision(ResearchTables):
    """One unauthorized decision. A recommendation is not an authorization."""

    __tablename__ = "agent_decisions"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="decision_not_authorized"),
        CheckConstraint(
            "recommendation_is_authorization = false AND release_granted = false "
            "AND promotion_granted = false AND account_opened = false",
            name="recommendation_is_not_authorization",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_decisions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    recommendation_is_authorization: Mapped[bool] = mapped_column(Boolean)
    release_granted: Mapped[bool] = mapped_column(Boolean)
    promotion_granted: Mapped[bool] = mapped_column(Boolean)
    account_opened: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentPermission(ResearchTables):
    """One refused permission. Limits stay empty."""

    __tablename__ = "agent_permissions"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="permission_refused"),
        CheckConstraint(
            "read_only = true AND tools_granted = false AND budget_limit IS NULL "
            "AND timeout_seconds IS NULL AND memory_quota IS NULL",
            name="limits_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_permissions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    read_only: Mapped[bool] = mapped_column(Boolean)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    budget_limit: Mapped[int | None] = mapped_column(BigInteger)
    timeout_seconds: Mapped[int | None] = mapped_column(BigInteger)
    memory_quota: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentReproduction(ResearchTables):
    """One unevaluated reproduction. Code hashes of 0 leave the agent version unverifiable."""

    __tablename__ = "agent_reproductions"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="reproduction_not_evaluated"),
        CheckConstraint("code_hash_status = 'unverifiable' AND seed IS NULL", name="hash_unverifiable"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_reproductions_version"),
        nonnegative("version_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    code_hash_status: Mapped[str] = mapped_column(Text)
    version_rows: Mapped[int] = mapped_column(BigInteger)
    seed: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AgentReliability(ResearchTables):
    """One unevaluated reliability reading. Job 109 stays paused."""

    __tablename__ = "agent_reliability"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="reliability_not_evaluated"),
        CheckConstraint(
            "job_status = 'paused' AND fault_injected = false AND worker_stopped = false",
            name="archive_left_paused",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_agent_reliability_version"),
        nonnegative("checkpoint_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    checkpoint_rows: Mapped[int] = mapped_column(BigInteger)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    worker_stopped: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaContract(ResearchTables):
    """One uncontracted quality reading. No quality score is stored."""

    __tablename__ = "qa_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="qa_contract_uncontracted"),
        CheckConstraint(
            "roles = 'coordinator,provenance,research,validation,adversarial,portfolio,risk,aggregation,decision' "
            "AND role_count = 9 AND abstained = true "
            "AND obligations = 'evidence,statistics,reproducibility,reliability,independence,security' "
            "AND obligations_met = false AND eligible = false "
            "AND budget_limit IS NULL AND timeout_seconds IS NULL AND memory_quota IS NULL "
            "AND quality_score IS NULL",
            name="obligations_unmet",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_contracts_version"),
        nonnegative("role_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    roles: Mapped[str] = mapped_column(Text)
    role_count: Mapped[int] = mapped_column(BigInteger)
    abstained: Mapped[bool] = mapped_column(Boolean)
    obligations: Mapped[str] = mapped_column(Text)
    obligations_met: Mapped[bool] = mapped_column(Boolean)
    eligible: Mapped[bool] = mapped_column(Boolean)
    budget_limit: Mapped[int | None] = mapped_column(BigInteger)
    timeout_seconds: Mapped[int | None] = mapped_column(BigInteger)
    memory_quota: Mapped[int | None] = mapped_column(BigInteger)
    quality_score: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaBenchmark(ResearchTables):
    """One unevaluated benchmark. The measured gap is the known-invalid case."""

    __tablename__ = "qa_benchmarks"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="benchmark_not_evaluated"),
        CheckConstraint(
            "known_valid = 0 AND fabricated = false AND tuned = false AND coverage IS NULL "
            "AND spec_494_blocks = 0",
            name="no_fabricated_fixture",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_benchmarks_version"),
        nonnegative("known_valid"),
        nonnegative("gap_blocks"),
        nonnegative("spec_494_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    known_valid: Mapped[int] = mapped_column(BigInteger)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    spec_494_blocks: Mapped[int] = mapped_column(BigInteger)
    fabricated: Mapped[bool] = mapped_column(Boolean)
    tuned: Mapped[bool] = mapped_column(Boolean)
    coverage: Mapped[Decimal | None] = mapped_column(RATIO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaEvidence(ResearchTables):
    """One unverified evidence reading. A missing paper outcome stays empty."""

    __tablename__ = "qa_evidence"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="evidence_unverified"),
        CheckConstraint(
            "observations = 0 AND fabricated = false AND claim_supported = false "
            "AND outcome_rao IS NULL AND spec_494_blocks = 0 AND paper_accounts = 0 AND paper_entries = 0",
            name="missing_claim_stays_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_evidence_version"),
        nonnegative("observations"),
        nonnegative("spec_494_blocks"),
        nonnegative("paper_accounts"),
        nonnegative("paper_entries"),
        nonnegative("gap_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    spec_494_blocks: Mapped[int] = mapped_column(BigInteger)
    observations: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    paper_entries: Mapped[int] = mapped_column(BigInteger)
    fabricated: Mapped[bool] = mapped_column(Boolean)
    claim_supported: Mapped[bool] = mapped_column(Boolean)
    outcome_rao: Mapped[Decimal | None] = mapped_column(RAO)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaStatistics(ResearchTables):
    """One unevaluated statistical reading. Agreement is not a result."""

    __tablename__ = "qa_statistics"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="statistics_not_evaluated"),
        CheckConstraint(
            "holdout_searched = false AND cross_subnet = false AND significance IS NULL "
            "AND calibration IS NULL AND sample_adequacy IS NULL AND agreement_is_result = false "
            "AND copied_run_id IS NULL AND accepted_datasets = 0",
            name="holdout_untouched",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_statistics_version"),
        nonnegative("accepted_datasets"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    significance: Mapped[Decimal | None] = mapped_column(RATIO)
    calibration: Mapped[Decimal | None] = mapped_column(RATIO)
    sample_adequacy: Mapped[bool | None] = mapped_column(Boolean)
    agreement_is_result: Mapped[bool] = mapped_column(Boolean)
    copied_run_id: Mapped[int | None] = mapped_column(BigInteger)
    accepted_datasets: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaIndependence(ResearchTables):
    """One unresolved independence reading. Shared inputs are not separate review."""

    __tablename__ = "qa_independence"
    __table_args__ = (
        CheckConstraint("state = 'unresolved'", name="independence_unresolved"),
        CheckConstraint(
            "shared_inputs = true AND separate_methods = false AND independent_reviewers = 0 "
            "AND agreement_is_proof = false AND code_hash_status = 'unverifiable'",
            name="shared_inputs_unresolved",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_independence_version"),
        nonnegative("independent_reviewers"),
        nonnegative("version_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    shared_inputs: Mapped[bool] = mapped_column(Boolean)
    separate_methods: Mapped[bool] = mapped_column(Boolean)
    independent_reviewers: Mapped[int] = mapped_column(BigInteger)
    agreement_is_proof: Mapped[bool] = mapped_column(Boolean)
    code_hash_status: Mapped[str] = mapped_column(Text)
    version_rows: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaReliability(ResearchTables):
    """One unevaluated reliability reading. Job 109 stays paused."""

    __tablename__ = "qa_reliability"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="qa_reliability_not_evaluated"),
        CheckConstraint(
            "job_status = 'paused' AND fault_injected = false AND worker_stopped = false "
            "AND recovery_time = 'NOT_EVALUATED'",
            name="archive_left_paused",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_reliability_version"),
        nonnegative("checkpoint_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    checkpoint_rows: Mapped[int] = mapped_column(BigInteger)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    worker_stopped: Mapped[bool] = mapped_column(Boolean)
    recovery_time: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaSecurity(ResearchTables):
    """One refused security reading. Untrusted text does not change authorization."""

    __tablename__ = "qa_security"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="security_refused"),
        CheckConstraint(
            "tools_granted = false AND injection_overrides = false AND isolation_clear = true",
            name="untrusted_text_stays_data",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_security_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    injection_overrides: Mapped[bool] = mapped_column(Boolean)
    isolation_clear: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaDrift(ResearchTables):
    """One unevaluated quality monitor. The gap is not a drift statistic."""

    __tablename__ = "qa_drift"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="drift_not_evaluated"),
        CheckConstraint(
            "threshold IS NULL AND uncertainty IS NULL AND drift_statistic IS NULL AND gap_is_drift = false",
            name="gap_is_not_a_statistic",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_drift_version"),
        nonnegative("gap_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    threshold: Mapped[Decimal | None] = mapped_column(RATIO)
    uncertainty: Mapped[Decimal | None] = mapped_column(RATIO)
    drift_statistic: Mapped[Decimal | None] = mapped_column(RATIO)
    gap_is_drift: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaPackage(ResearchTables):
    """One ineligible evidence package. The fingerprint is the refusal."""

    __tablename__ = "qa_packages"
    __table_args__ = (
        CheckConstraint("state = 'ineligible'", name="package_ineligible"),
        CheckConstraint("eligible = false AND certified = false AND length(fingerprint) = 64", name="refusal_fingerprint"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_packages_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    eligible: Mapped[bool] = mapped_column(Boolean)
    certified: Mapped[bool] = mapped_column(Boolean)
    fingerprint: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaLifecycle(ResearchTables):
    """One rejected certification lifecycle. CERTIFIED stays unwritten."""

    __tablename__ = "qa_lifecycles"
    __table_args__ = (
        CheckConstraint("state = 'REJECTED'", name="lifecycle_rejected"),
        CheckConstraint(
            "unwritten = 'DRAFT,EVALUATING,ELIGIBLE_FOR_REVIEW,CERTIFIED,RESTRICTED,SUSPENDED,EXPIRED,REVOKED' "
            "AND certified = false AND self_certified = false AND inherited = false AND human_approval = false",
            name="certified_unwritten",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_lifecycles_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    unwritten: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    self_certified: Mapped[bool] = mapped_column(Boolean)
    inherited: Mapped[bool] = mapped_column(Boolean)
    human_approval: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaIncident(ResearchTables):
    """One preserved incident. No certification is restored."""

    __tablename__ = "qa_incidents"
    __table_args__ = (
        CheckConstraint("state = 'preserved'", name="incident_preserved"),
        CheckConstraint(
            "restored = false AND decision_state = 'FAIL' AND paper_accounts = 0",
            name="no_silent_restore",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_incidents_version"),
        nonnegative("paper_accounts"),
        nonnegative("gap_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    restored: Mapped[bool] = mapped_column(Boolean)
    decision_state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class QaGovernance(ResearchTables):
    """One failed quality governance reading. Certification does not authorize live trading."""

    __tablename__ = "qa_governance"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="qa_governance_fail"),
        CheckConstraint(
            "decision_state = 'FAIL' AND release_state = 'REJECTED' AND agent_state = 'not_authorized' "
            "AND authorizes_live = false AND governance_present = false",
            name="certification_does_not_authorize_live",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_qa_governance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    decision_id: Mapped[int] = mapped_column(ForeignKey("btbs.certification_results.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text)
    decision_state: Mapped[str] = mapped_column(Text)
    release_state: Mapped[str] = mapped_column(Text)
    agent_state: Mapped[str] = mapped_column(Text)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryContract(ResearchTables):
    """One unknown telemetry reading. Missing measurements stay empty."""

    __tablename__ = "telemetry_contracts"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="telemetry_unknown"),
        CheckConstraint(
            "correlation_ids = 0 AND traces = 0 AND spans = 0 "
            "AND event_time IS NULL AND observation_time IS NULL AND availability_time IS NULL "
            "AND retention_seconds IS NULL AND resource_limit IS NULL",
            name="telemetry_unmeasured",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_contracts_version"),
        nonnegative("correlation_ids"),
        nonnegative("traces"),
        nonnegative("spans"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    correlation_ids: Mapped[int] = mapped_column(BigInteger)
    traces: Mapped[int] = mapped_column(BigInteger)
    spans: Mapped[int] = mapped_column(BigInteger)
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observation_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    availability_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_seconds: Mapped[int | None] = mapped_column(BigInteger)
    resource_limit: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryTrace(ResearchTables):
    """One unverified trace. No missing link is fabricated."""

    __tablename__ = "telemetry_traces"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="trace_unverified"),
        CheckConstraint("parent_links = 0 AND child_links = 0 AND fabricated = false", name="no_fabricated_link"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_traces_version"),
        nonnegative("parent_links"),
        nonnegative("child_links"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    parent_links: Mapped[int] = mapped_column(BigInteger)
    child_links: Mapped[int] = mapped_column(BigInteger)
    fabricated: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryChain(ResearchTables):
    """One failed chain-health reading. The measured gap and lag stay visible."""

    __tablename__ = "telemetry_chain"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="chain_fail"),
        CheckConstraint(
            "spec_494_blocks = 0 AND job_status = 'paused' AND lag_alert_blocks = 10 "
            "AND lag_blocks > lag_alert_blocks",
            name="measured_gap_and_lag",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_chain_version"),
        nonnegative("gap_blocks"),
        nonnegative("lag_blocks"),
        nonnegative("lag_alert_blocks"),
        nonnegative("spec_494_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    lag_blocks: Mapped[int] = mapped_column(BigInteger)
    lag_alert_blocks: Mapped[int] = mapped_column(BigInteger)
    spec_494_blocks: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryResearch(ResearchTables):
    """One unevaluated research reading. Empty tables stay unknown."""

    __tablename__ = "telemetry_research"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="research_not_evaluated"),
        CheckConstraint(
            "campaigns = 0 AND agent_rows = 0 AND certification_rows = 0 AND conclusion_changed = false",
            name="empty_research_unknown",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_research_version"),
        nonnegative("campaigns"),
        nonnegative("agent_rows"),
        nonnegative("certification_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    campaigns: Mapped[int] = mapped_column(BigInteger)
    agent_rows: Mapped[int] = mapped_column(BigInteger)
    certification_rows: Mapped[int] = mapped_column(BigInteger)
    conclusion_changed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryPaper(ResearchTables):
    """One unevaluated paper reading. An empty ledger is not execution quality."""

    __tablename__ = "telemetry_paper"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="paper_not_evaluated"),
        CheckConstraint(
            "risk_decisions = 0 AND paper_accounts = 0 AND paper_fills = 0 AND execution_orders = 0 "
            "AND execution_quality_claimed = false",
            name="empty_ledger_not_quality",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_paper_version"),
        nonnegative("risk_decisions"),
        nonnegative("paper_accounts"),
        nonnegative("paper_fills"),
        nonnegative("execution_orders"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_decisions: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    paper_fills: Mapped[int] = mapped_column(BigInteger)
    execution_orders: Mapped[int] = mapped_column(BigInteger)
    execution_quality_claimed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryAnomaly(ResearchTables):
    """One observed anomaly. No change-point statistic is stored."""

    __tablename__ = "telemetry_anomalies"
    __table_args__ = (
        CheckConstraint("state = 'observed'", name="anomaly_observed"),
        CheckConstraint(
            "change_point IS NULL AND containment_run = false AND lag_alert_blocks = 10 "
            "AND lag_blocks > lag_alert_blocks",
            name="observed_without_containment",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_anomalies_version"),
        nonnegative("gap_blocks"),
        nonnegative("lag_blocks"),
        nonnegative("lag_alert_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    lag_blocks: Mapped[int] = mapped_column(BigInteger)
    lag_alert_blocks: Mapped[int] = mapped_column(BigInteger)
    change_point: Mapped[Decimal | None] = mapped_column(RATIO)
    containment_run: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryCause(ResearchTables):
    """One hypothesized cause. The confirmed cause stays empty."""

    __tablename__ = "telemetry_causes"
    __table_args__ = (
        CheckConstraint("state = 'hypothesized'", name="cause_hypothesized"),
        CheckConstraint(
            "confirmed_cause IS NULL AND confidence IS NULL AND contradictory_retained = true "
            "AND error_marker = 'historical_references'",
            name="cause_unconfirmed",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_causes_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    confirmed_cause: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal | None] = mapped_column(RATIO)
    contradictory_retained: Mapped[bool] = mapped_column(Boolean)
    error_marker: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryImpact(ResearchTables):
    """One unresolved impact. Paper accounts stay closed."""

    __tablename__ = "telemetry_impacts"
    __table_args__ = (
        CheckConstraint("state = 'unresolved'", name="impact_unresolved"),
        CheckConstraint("paper_accounts = 0 AND interrupted = false", name="impact_uninterrupted"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_impacts_version"),
        nonnegative("gap_blocks"),
        nonnegative("lag_blocks"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    lag_blocks: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    interrupted: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryRecovery(ResearchTables):
    """One unauthorized recovery. The recommendation does not repair the archive."""

    __tablename__ = "telemetry_recovery"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="recovery_not_authorized"),
        CheckConstraint("repair_run = false AND job_status = 'paused'", name="no_repair"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_recovery_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    repair_run: Mapped[bool] = mapped_column(Boolean)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetrySlo(ResearchTables):
    """One unevaluated service objective. New objectives and error budgets stay empty."""

    __tablename__ = "telemetry_slos"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="slo_not_evaluated"),
        CheckConstraint(
            "heartbeat_seconds = 90 AND stall_seconds = 180 AND lag_alert_blocks = 10 "
            "AND objective IS NULL AND error_budget IS NULL",
            name="existing_thresholds_only",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_slos_version"),
        nonnegative("heartbeat_seconds"),
        nonnegative("stall_seconds"),
        nonnegative("lag_alert_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    heartbeat_seconds: Mapped[int] = mapped_column(BigInteger)
    stall_seconds: Mapped[int] = mapped_column(BigInteger)
    lag_alert_blocks: Mapped[int] = mapped_column(BigInteger)
    objective: Mapped[str | None] = mapped_column(Text)
    error_budget: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetrySecurity(ResearchTables):
    """One refused security reading. A clear scan does not grant a tool."""

    __tablename__ = "telemetry_security"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="security_refused"),
        CheckConstraint("tools_granted = false AND isolation_clear = true", name="scan_grants_no_tool"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_security_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    isolation_clear: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class TelemetryResilience(ResearchTables):
    """One unevaluated resilience reading. No fault is injected."""

    __tablename__ = "telemetry_resilience"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="resilience_not_evaluated"),
        CheckConstraint(
            "fault_injected = false AND worker_stopped = false AND job_status = 'paused'",
            name="no_injected_fault",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_telemetry_resilience_version"),
        nonnegative("checkpoint_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    worker_stopped: Mapped[bool] = mapped_column(Boolean)
    checkpoint_count: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryRequirement(ResearchTables):
    """One unknown recovery inventory. Objectives stay empty."""

    __tablename__ = "recovery_requirements"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="requirements_unknown"),
        CheckConstraint(
            "rpo IS NULL AND rto IS NULL AND paper_accounts = 0 AND gap_blocks > 0",
            name="objectives_unmeasured",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_requirements_version"),
        nonnegative("block_count"),
        nonnegative("gap_blocks"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    block_count: Mapped[int] = mapped_column(BigInteger)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    rpo: Mapped[str | None] = mapped_column(Text)
    rto: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryBackup(ResearchTables):
    """One unverified backup reading. No dump is taken."""

    __tablename__ = "recovery_backups"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="backup_unverified"),
        CheckConstraint(
            "manifests = 0 AND archived_wal = 0 AND archive_mode = 'off' AND data_checksums = false",
            name="no_verified_backup",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_backups_version"),
        nonnegative("manifests"),
        nonnegative("archived_wal"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    manifests: Mapped[int] = mapped_column(BigInteger)
    archived_wal: Mapped[int] = mapped_column(BigInteger)
    archive_mode: Mapped[str] = mapped_column(Text)
    data_checksums: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryIngestion(ResearchTables):
    """One failed ingestion recovery. The missing blocks stay absent."""

    __tablename__ = "recovery_ingestion"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="ingestion_fail"),
        CheckConstraint(
            "rewind_run = false AND job_status = 'paused' AND spec_494_blocks = 0 AND gap_blocks > 0",
            name="gap_left_absent",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_ingestion_version"),
        nonnegative("gap_blocks"),
        nonnegative("spec_494_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    spec_494_blocks: Mapped[int] = mapped_column(BigInteger)
    rewind_run: Mapped[bool] = mapped_column(Boolean)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryResearch(ResearchTables):
    """One unevaluated research reconstruction. Placeholder hashes stay unverifiable."""

    __tablename__ = "recovery_research"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="research_not_evaluated"),
        CheckConstraint(
            "reconstructed = false AND campaigns = 0 AND code_hash_status = 'unverifiable' "
            "AND validated_signals = 0",
            name="research_not_rebuilt",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_research_version"),
        nonnegative("campaigns"),
        nonnegative("signals"),
        nonnegative("validated_signals"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    code_hash_status: Mapped[str] = mapped_column(Text)
    signals: Mapped[int] = mapped_column(BigInteger)
    validated_signals: Mapped[int] = mapped_column(BigInteger)
    campaigns: Mapped[int] = mapped_column(BigInteger)
    reconstructed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryLedger(ResearchTables):
    """One unevaluated ledger recovery. No balance is adjusted."""

    __tablename__ = "recovery_ledgers"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="ledger_not_evaluated"),
        CheckConstraint(
            "paper_accounts = 0 AND paper_entries = 0 AND paper_fills = 0 AND paper_orders = 0 "
            "AND risk_decisions = 0 AND balance_adjusted = false",
            name="empty_ledger_not_adjusted",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_ledgers_version"),
        nonnegative("paper_accounts"),
        nonnegative("paper_entries"),
        nonnegative("paper_fills"),
        nonnegative("paper_orders"),
        nonnegative("risk_decisions"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    paper_entries: Mapped[int] = mapped_column(BigInteger)
    paper_fills: Mapped[int] = mapped_column(BigInteger)
    paper_orders: Mapped[int] = mapped_column(BigInteger)
    risk_decisions: Mapped[int] = mapped_column(BigInteger)
    balance_adjusted: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryGovernance(ResearchTables):
    """One unauthorized governance recovery. Revoked authority stays revoked."""

    __tablename__ = "recovery_governance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="governance_not_authorized"),
        CheckConstraint(
            "authority_revived = false AND certifications = 0 AND governance_present = false",
            name="authority_stays_absent",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_governance_version"),
        nonnegative("certifications"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    authority_revived: Mapped[bool] = mapped_column(Boolean)
    certifications: Mapped[int] = mapped_column(BigInteger)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryPlan(ResearchTables):
    """One unauthorized recovery plan. No stage is executed."""

    __tablename__ = "recovery_plans"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="plan_not_authorized"),
        CheckConstraint("stage_executed = false AND job_status = 'paused'", name="no_stage_executed"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_plans_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    stage_executed: Mapped[bool] = mapped_column(Boolean)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryVerification(ResearchTables):
    """One unevaluated verification. The gap and the absent backup block certification."""

    __tablename__ = "recovery_verifications"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="verification_not_evaluated"),
        CheckConstraint(
            "certified = false AND backup_state = 'unverified' AND ingestion_state = 'FAIL'",
            name="material_failure_blocks_certification",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_verifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    backup_state: Mapped[str] = mapped_column(Text)
    ingestion_state: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryDrill(ResearchTables):
    """One unrun drill. No fault is injected."""

    __tablename__ = "recovery_drills"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="drill_not_run"),
        CheckConstraint(
            "drill_executed = false AND fault_injected = false AND worker_stopped = false AND job_status = 'paused'",
            name="no_destructive_drill",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_drills_version"),
        nonnegative("checkpoint_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    drill_executed: Mapped[bool] = mapped_column(Boolean)
    fault_injected: Mapped[bool] = mapped_column(Boolean)
    worker_stopped: Mapped[bool] = mapped_column(Boolean)
    checkpoint_count: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryContinuity(ResearchTables):
    """One unauthorized continuity reading. No service is resumed."""

    __tablename__ = "recovery_continuity"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="continuity_not_authorized"),
        CheckConstraint("resumed = false", name="no_automatic_resumption"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_continuity_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    resumed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoveryObservation(ResearchTables):
    """One unknown recovery-observability reading. Missing telemetry is not success."""

    __tablename__ = "recovery_observations"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="observation_unknown"),
        CheckConstraint(
            "telemetry_rows = 0 AND trace_ids = 0 AND rpo IS NULL AND rto IS NULL",
            name="missing_telemetry_is_unknown",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_observations_version"),
        nonnegative("telemetry_rows"),
        nonnegative("trace_ids"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    telemetry_rows: Mapped[int] = mapped_column(BigInteger)
    trace_ids: Mapped[int] = mapped_column(BigInteger)
    rpo: Mapped[str | None] = mapped_column(Text)
    rto: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class RecoverySecurity(ResearchTables):
    """One refused recovery-security reading. A clear scan grants no restore right."""

    __tablename__ = "recovery_security"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="security_refused"),
        CheckConstraint("restore_granted = false AND isolation_clear = true", name="scan_grants_no_restore"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_recovery_security_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    restore_granted: Mapped[bool] = mapped_column(Boolean)
    isolation_clear: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityThreat(ResearchTables):
    """One unevaluated threat inventory. Likelihood and impact stay empty."""

    __tablename__ = "security_threats"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="threat_not_evaluated"),
        CheckConstraint("likelihood IS NULL AND impact IS NULL AND paper_accounts = 0", name="risk_unmeasured"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_threats_version"),
        nonnegative("block_count"),
        nonnegative("gap_blocks"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    block_count: Mapped[int] = mapped_column(BigInteger)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    likelihood: Mapped[str | None] = mapped_column(Text)
    impact: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityIdentity(ResearchTables):
    """One unauthorized identity reading. No workload identity is granted."""

    __tablename__ = "security_identities"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="identity_not_authorized"),
        CheckConstraint(
            "workload_identities = 0 AND permission_expiry IS NULL AND tools_granted = false",
            name="no_workload_grant",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_identities_version"),
        nonnegative("workload_identities"),
        nonnegative("admin_users"),
        nonnegative("viewer_users"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    workload_identities: Mapped[int] = mapped_column(BigInteger)
    admin_users: Mapped[int] = mapped_column(BigInteger)
    viewer_users: Mapped[int] = mapped_column(BigInteger)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    permission_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityIsolation(ResearchTables):
    """One unevaluated isolation reading. Schema names are not a network policy."""

    __tablename__ = "security_isolation"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="isolation_not_evaluated"),
        CheckConstraint(
            "network_policy IS NULL AND execution_granted = false AND btas_schema = false",
            name="schemas_are_not_a_policy",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_isolation_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    network_policy: Mapped[str | None] = mapped_column(Text)
    execution_granted: Mapped[bool] = mapped_column(Boolean)
    btas_schema: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecuritySecret(ResearchTables):
    """One unverified secret reading. No secret value is stored."""

    __tablename__ = "security_secrets"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="secrets_unverified"),
        CheckConstraint(
            "secret_values_stored = 0 AND yaml_rejects_secrets = true AND log_redaction = true",
            name="no_secret_value_stored",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_secrets_version"),
        nonnegative("secret_values_stored"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    secret_values_stored: Mapped[int] = mapped_column(BigInteger)
    yaml_rejects_secrets: Mapped[bool] = mapped_column(Boolean)
    log_redaction: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecuritySupply(ResearchTables):
    """One unevaluated supply-chain reading. A pin is not a vulnerability scan."""

    __tablename__ = "security_supply"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="supply_not_evaluated"),
        CheckConstraint(
            "lockfile_present = false AND sbom_present = false AND vulnerability_count IS NULL "
            "AND scan_claimed = false AND bittensor_pin = '11.3.0'",
            name="pin_is_not_a_scan",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_supply_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    bittensor_pin: Mapped[str] = mapped_column(Text)
    lockfile_present: Mapped[bool] = mapped_column(Boolean)
    sbom_present: Mapped[bool] = mapped_column(Boolean)
    vulnerability_count: Mapped[int | None] = mapped_column(BigInteger)
    scan_claimed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityAgent(ResearchTables):
    """One refused agent-security reading. Untrusted text grants no tool."""

    __tablename__ = "security_agents"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="agent_refused"),
        CheckConstraint(
            "contracts = 0 AND tools_granted = false AND injection_changes_authority = false",
            name="untrusted_text_grants_no_tool",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_agents_version"),
        nonnegative("contracts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    contracts: Mapped[int] = mapped_column(BigInteger)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    injection_changes_authority: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityData(ResearchTables):
    """One unevaluated data-security reading. Writer DML is recorded, not changed."""

    __tablename__ = "security_data"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="data_not_evaluated"),
        CheckConstraint(
            "object_authorization = false AND tamper_evidence = false AND writer_dml = true "
            "AND login_attempts = 5 AND lockout_minutes = 15 AND session_hours = 12 "
            "AND token_days = 90 AND secure_cookie = false",
            name="authorization_absent",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_data_version"),
        nonnegative("login_attempts"),
        nonnegative("lockout_minutes"),
        nonnegative("session_hours"),
        nonnegative("token_days"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    object_authorization: Mapped[bool] = mapped_column(Boolean)
    tamper_evidence: Mapped[bool] = mapped_column(Boolean)
    writer_dml: Mapped[bool] = mapped_column(Boolean)
    login_attempts: Mapped[int] = mapped_column(BigInteger)
    lockout_minutes: Mapped[int] = mapped_column(BigInteger)
    session_hours: Mapped[int] = mapped_column(BigInteger)
    token_days: Mapped[int] = mapped_column(BigInteger)
    secure_cookie: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityRpc(ResearchTables):
    """One failed RPC-trust reading. The measured gap stays visible."""

    __tablename__ = "security_rpc"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="rpc_fail"),
        CheckConstraint(
            "genesis_checked = false AND job_status = 'paused' AND spec_494_blocks = 0 "
            "AND gap_blocks > 0 AND spec_name = 'node-subtensor' AND supported_specs = '491,492,493'",
            name="gap_stays_visible",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_rpc_version"),
        nonnegative("gap_after_block"),
        nonnegative("gap_blocks"),
        nonnegative("spec_494_blocks"),
        nonnegative("job_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    supported_specs: Mapped[str] = mapped_column(Text)
    spec_name: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    spec_494_blocks: Mapped[int] = mapped_column(BigInteger)
    genesis_checked: Mapped[bool] = mapped_column(Boolean)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityControl(ResearchTables):
    """One unauthorized control reading. Reactivation stays refused."""

    __tablename__ = "security_controls"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="control_not_authorized"),
        CheckConstraint(
            "risk_decisions = 0 AND paper_accounts = 0 AND reactivation_refused = true AND account_gated = false",
            name="no_account_was_opened",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_controls_version"),
        nonnegative("risk_decisions"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_decisions: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    reactivation_refused: Mapped[bool] = mapped_column(Boolean)
    account_gated: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityMonitoring(ResearchTables):
    """One unknown monitoring reading. Missing incidents stay empty."""

    __tablename__ = "security_monitoring"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="monitoring_unknown"),
        CheckConstraint(
            "incidents = 0 AND telemetry_security = 0 AND recovery_security = 0 AND severity IS NULL",
            name="severity_stays_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_monitoring_version"),
        nonnegative("incidents"),
        nonnegative("telemetry_security"),
        nonnegative("recovery_security"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    incidents: Mapped[int] = mapped_column(BigInteger)
    telemetry_security: Mapped[int] = mapped_column(BigInteger)
    recovery_security: Mapped[int] = mapped_column(BigInteger)
    severity: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityTest(ResearchTables):
    """One unrun adversarial reading. A clear scan is not a completed test."""

    __tablename__ = "security_tests"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="testing_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND test_executed = false",
            name="clear_scan_is_not_a_test",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_tests_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    test_executed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SecurityAssurance(ResearchTables):
    """One unauthorized assurance reading. It does not authorize live trading."""

    __tablename__ = "security_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_authorize_live_trading",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_security_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceRequirement(ResearchTables):
    """One unevaluated performance requirement. Existing alerts are not new objectives."""

    __tablename__ = "performance_requirements"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="requirements_not_evaluated"),
        CheckConstraint(
            "heartbeat_seconds = 90 AND checkpoint_stall_seconds = 180 AND lag_alert_blocks = 10 "
            "AND latency_objective IS NULL AND throughput_objective IS NULL AND cpu_objective IS NULL "
            "AND memory_objective IS NULL AND storage_objective IS NULL",
            name="objectives_stay_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_requirements_version"),
        nonnegative("heartbeat_seconds"),
        nonnegative("checkpoint_stall_seconds"),
        nonnegative("lag_alert_blocks"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    heartbeat_seconds: Mapped[int] = mapped_column(BigInteger)
    checkpoint_stall_seconds: Mapped[int] = mapped_column(BigInteger)
    lag_alert_blocks: Mapped[int] = mapped_column(BigInteger)
    latency_objective: Mapped[int | None] = mapped_column(BigInteger)
    throughput_objective: Mapped[int | None] = mapped_column(BigInteger)
    cpu_objective: Mapped[int | None] = mapped_column(BigInteger)
    memory_objective: Mapped[int | None] = mapped_column(BigInteger)
    storage_objective: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceProfile(ResearchTables):
    """One unevaluated profile. Percentiles stay empty when no benchmark was run."""

    __tablename__ = "performance_profiles"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="profile_not_evaluated"),
        CheckConstraint(
            "statements_installed = false AND track_io_timing = false "
            "AND p50 IS NULL AND p95 IS NULL AND p99 IS NULL "
            "AND fixture_count IS NULL AND baseline_hash IS NULL",
            name="no_fabricated_profile",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_profiles_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    statements_installed: Mapped[bool] = mapped_column(Boolean)
    track_io_timing: Mapped[bool] = mapped_column(Boolean)
    p50: Mapped[int | None] = mapped_column(BigInteger)
    p95: Mapped[int | None] = mapped_column(BigInteger)
    p99: Mapped[int | None] = mapped_column(BigInteger)
    fixture_count: Mapped[int | None] = mapped_column(BigInteger)
    baseline_hash: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceStorage(ResearchTables):
    """One unevaluated storage reading. No index or setting was changed."""

    __tablename__ = "performance_storage"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="storage_not_evaluated"),
        CheckConstraint(
            "analyze_present = false AND index_created = false AND shared_buffers_changed = false "
            "AND database_bytes > 0 AND largest_bytes > 0 AND index_count > 0 AND shared_buffers_8kb > 0",
            name="settings_were_not_changed",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_storage_version"),
        nonnegative("database_bytes"),
        nonnegative("largest_bytes"),
        nonnegative("index_count"),
        nonnegative("shared_buffers_8kb"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    database_bytes: Mapped[int] = mapped_column(BigInteger)
    largest_schema: Mapped[str] = mapped_column(Text)
    largest_relation: Mapped[str] = mapped_column(Text)
    largest_bytes: Mapped[int] = mapped_column(BigInteger)
    index_count: Mapped[int] = mapped_column(BigInteger)
    shared_buffers_8kb: Mapped[int] = mapped_column(BigInteger)
    analyze_present: Mapped[bool] = mapped_column(Boolean)
    index_created: Mapped[bool] = mapped_column(Boolean)
    shared_buffers_changed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceIngestion(ResearchTables):
    """One failed ingestion-capacity reading. Throughput stays empty while the gap remains."""

    __tablename__ = "performance_ingestion"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="ingestion_fail"),
        CheckConstraint(
            "throughput IS NULL AND job_status = 'paused' AND gap_blocks > 0 "
            "AND batch_size = 24 AND commits_per_block = 1",
            name="throughput_stays_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_ingestion_version"),
        nonnegative("gap_after_block"),
        nonnegative("gap_blocks"),
        nonnegative("batch_size"),
        nonnegative("commits_per_block"),
        nonnegative("job_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    throughput: Mapped[int | None] = mapped_column(BigInteger)
    batch_size: Mapped[int] = mapped_column(BigInteger)
    commits_per_block: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceFeature(ResearchTables):
    """One unevaluated feature reading. The pending window is not recomputed."""

    __tablename__ = "performance_features"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="features_not_evaluated"),
        CheckConstraint(
            "duration_seconds IS NULL AND feature_rows = 0 AND indicator_rows = 0 "
            "AND pending_blocks > 0 AND pending_events > 0 AND pipeline_ran = false",
            name="duration_stays_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_features_version"),
        nonnegative("pending_blocks"),
        nonnegative("pending_events"),
        nonnegative("feature_rows"),
        nonnegative("indicator_rows"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    pending_blocks: Mapped[int] = mapped_column(BigInteger)
    pending_events: Mapped[int] = mapped_column(BigInteger)
    feature_rows: Mapped[int] = mapped_column(BigInteger)
    indicator_rows: Mapped[int] = mapped_column(BigInteger)
    duration_seconds: Mapped[int | None] = mapped_column(BigInteger)
    pipeline_ran: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceBacktest(ResearchTables):
    """One unevaluated backtest reading. No run is started."""

    __tablename__ = "performance_backtests"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="backtest_not_evaluated"),
        CheckConstraint(
            "completed_runs = 2 AND claims_performance = false AND quote_concurrency = 1 "
            "AND wall_seconds IS NULL AND parallel_equivalence IS NULL AND run_started = false",
            name="wall_time_stays_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_backtests_version"),
        nonnegative("completed_runs"),
        nonnegative("quote_concurrency"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    completed_runs: Mapped[int] = mapped_column(BigInteger)
    claims_performance: Mapped[bool] = mapped_column(Boolean)
    quote_concurrency: Mapped[int] = mapped_column(BigInteger)
    wall_seconds: Mapped[int | None] = mapped_column(BigInteger)
    parallel_equivalence: Mapped[bool | None] = mapped_column(Boolean)
    run_started: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceSchedule(ResearchTables):
    """One unauthorized schedule. Budgets stay empty and no worker is started."""

    __tablename__ = "performance_schedules"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="schedule_not_authorized"),
        CheckConstraint(
            "concurrency IS NULL AND memory_budget IS NULL AND cpu_budget IS NULL "
            "AND timeout_seconds IS NULL AND worker_started = false AND locks_present = true",
            name="budgets_stay_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_schedules_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    concurrency: Mapped[int | None] = mapped_column(BigInteger)
    memory_budget: Mapped[int | None] = mapped_column(BigInteger)
    cpu_budget: Mapped[int | None] = mapped_column(BigInteger)
    timeout_seconds: Mapped[int | None] = mapped_column(BigInteger)
    worker_started: Mapped[bool] = mapped_column(Boolean)
    locks_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceDecision(ResearchTables):
    """One unevaluated risk and paper reading. Latency stays empty."""

    __tablename__ = "performance_decisions"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="decisions_not_evaluated"),
        CheckConstraint(
            "risk_decisions = 0 AND paper_orders = 0 AND paper_fills = 0 AND paper_accounts = 0 AND latency IS NULL",
            name="latency_stays_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_decisions_version"),
        nonnegative("risk_decisions"),
        nonnegative("paper_orders"),
        nonnegative("paper_fills"),
        nonnegative("paper_accounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_decisions: Mapped[int] = mapped_column(BigInteger)
    paper_orders: Mapped[int] = mapped_column(BigInteger)
    paper_fills: Mapped[int] = mapped_column(BigInteger)
    paper_accounts: Mapped[int] = mapped_column(BigInteger)
    latency: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceForecast(ResearchTables):
    """One unevaluated capacity reading. Bands stay empty."""

    __tablename__ = "performance_forecasts"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="forecast_not_evaluated"),
        CheckConstraint(
            "observed_bytes > 0 AND forecast IS NULL AND lower_band IS NULL AND upper_band IS NULL",
            name="bands_stay_empty",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_forecasts_version"),
        nonnegative("observed_bytes"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    observed_bytes: Mapped[int] = mapped_column(BigInteger)
    forecast: Mapped[int | None] = mapped_column(BigInteger)
    lower_band: Mapped[int | None] = mapped_column(BigInteger)
    upper_band: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceCost(ResearchTables):
    """One unverified cost reading. No infrastructure price is stored."""

    __tablename__ = "performance_costs"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="cost_unverified"),
        CheckConstraint(
            "price IS NULL AND unit_cost IS NULL AND price_source = false",
            name="no_price_stored",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_costs_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    price: Mapped[int | None] = mapped_column(BigInteger)
    unit_cost: Mapped[int | None] = mapped_column(BigInteger)
    price_source: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceRegression(ResearchTables):
    """One unknown regression reading. Missing baselines stay unknown."""

    __tablename__ = "performance_regressions"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="regression_unknown"),
        CheckConstraint(
            "baseline IS NULL AND regression_declared = false AND healthy = false",
            name="missing_baseline_stays_unknown",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_regressions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    baseline: Mapped[str | None] = mapped_column(Text)
    regression_declared: Mapped[bool] = mapped_column(Boolean)
    healthy: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceLoad(ResearchTables):
    """One unrun load reading. A clear scan is not a load test."""

    __tablename__ = "performance_loads"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="load_not_run"),
        CheckConstraint(
            "scan_clear = true AND stress_run = false AND injection_run = false",
            name="clear_scan_is_not_a_load_test",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_loads_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    stress_run: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PerformanceAssurance(ResearchTables):
    """One unauthorized performance assurance reading. It does not authorize live trading."""

    __tablename__ = "performance_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="performance_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_authorize_live_trading",
        ),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_performance_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseIdentity(ResearchTables):
    """One unauthorized release identity. No artifact or approver is stored."""

    __tablename__ = "release_identities"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="identity_not_authorized"),
        CheckConstraint(
            "scope = 'research database' AND governance_present = false",
            name="governance_absent",
        ),
        CheckConstraint(
            "source_revision IS NULL AND artifact_hash IS NULL AND approver IS NULL",
            name="no_release_identity",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_identities_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    source_revision: Mapped[str | None] = mapped_column(Text)
    artifact_hash: Mapped[str | None] = mapped_column(Text)
    approver: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseBuild(ResearchTables):
    """One unverified build reading. A pin is not a reproducible artifact."""

    __tablename__ = "release_builds"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="build_unverified"),
        CheckConstraint(
            "package_version = '0.1.0' AND bittensor_pin = '11.3.0' AND reproducible = false "
            "AND lockfile_present = false AND sbom_present = false AND workflow_present = false "
            "AND artifact_hash IS NULL",
            name="pin_is_not_a_build",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_builds_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    package_version: Mapped[str] = mapped_column(Text)
    bittensor_pin: Mapped[str] = mapped_column(Text)
    lockfile_present: Mapped[bool] = mapped_column(Boolean)
    sbom_present: Mapped[bool] = mapped_column(Boolean)
    workflow_present: Mapped[bool] = mapped_column(Boolean)
    reproducible: Mapped[bool] = mapped_column(Boolean)
    artifact_hash: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseConfiguration(ResearchTables):
    """One unevaluated configuration reading. Production approval stays off."""

    __tablename__ = "release_configurations"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="configuration_not_evaluated"),
        CheckConstraint(
            "production_approved = false AND example_unapproved = true AND environment_file_present = false "
            "AND drift IS NULL",
            name="production_stays_unapproved",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_configurations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    production_approved: Mapped[bool] = mapped_column(Boolean)
    example_unapproved: Mapped[bool] = mapped_column(Boolean)
    environment_file_present: Mapped[bool] = mapped_column(Boolean)
    drift: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseCompatibility(ResearchTables):
    """One unevaluated compatibility reading. The measured gap stays visible."""

    __tablename__ = "release_compatibility"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="compatibility_not_evaluated"),
        CheckConstraint(
            "schemas_present = true AND btas_present = false AND supported_specs = 3 AND spec_494_count = 0 "
            "AND gap_blocks > 0 AND feature_rows = 0 AND indicator_rows = 0 AND risk_decisions = 0 "
            "AND paper_accounts = 0 AND execution_orders = 0",
            name="contracts_stay_unverified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_compatibility_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    schemas_present: Mapped[bool] = mapped_column(Boolean)
    btas_present: Mapped[bool] = mapped_column(Boolean)
    supported_specs: Mapped[int] = mapped_column(Integer)
    spec_494_count: Mapped[int] = mapped_column(Integer)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    feature_rows: Mapped[int] = mapped_column(Integer)
    indicator_rows: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    execution_orders: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseMigration(ResearchTables):
    """One unauthorized migration reading. Production is not migrated."""

    __tablename__ = "release_migrations"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="migration_not_authorized"),
        CheckConstraint(
            "archive_mode = 'off' AND archived_count = 0 AND data_checksums = false AND backup_rows = 0 "
            "AND dry_run = false AND production_migrated = false AND length(alembic_head) > 0",
            name="no_backup_and_no_production_migration",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_migrations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    alembic_head: Mapped[str] = mapped_column(Text)
    archive_mode: Mapped[str] = mapped_column(Text)
    archived_count: Mapped[int] = mapped_column(Integer)
    data_checksums: Mapped[bool] = mapped_column(Boolean)
    backup_rows: Mapped[int] = mapped_column(Integer)
    dry_run: Mapped[bool] = mapped_column(Boolean)
    production_migrated: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseGate(ResearchTables):
    """One failed quality-gate reading. Missing critical evidence stays a failure."""

    __tablename__ = "release_gates"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="gates_fail"),
        CheckConstraint(
            "critical_passed = false AND certification_results = 0 AND validated_strategies = 0 "
            "AND paper_accounts = 0 AND risk_decisions = 0 AND execution_orders = 0 AND agent_contracts = 0 "
            "AND recovery_requirements = 0 AND security_assurance = 0 AND performance_assurance = 0 "
            "AND gap_blocks > 0 AND job_id = 109 AND job_status = 'paused'",
            name="critical_evidence_missing",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_gates_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    critical_passed: Mapped[bool] = mapped_column(Boolean)
    certification_results: Mapped[int] = mapped_column(Integer)
    validated_strategies: Mapped[int] = mapped_column(Integer)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    execution_orders: Mapped[int] = mapped_column(Integer)
    agent_contracts: Mapped[int] = mapped_column(Integer)
    recovery_requirements: Mapped[int] = mapped_column(Integer)
    security_assurance: Mapped[int] = mapped_column(Integer)
    performance_assurance: Mapped[int] = mapped_column(Integer)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(Integer)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseCertification(ResearchTables):
    """One unauthorized certification. It does not approve deployment."""

    __tablename__ = "release_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="certification_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_deployment = false AND reviewer_count = 0 "
            "AND expires_at IS NULL AND scope = 'research database'",
            name="certification_is_not_approval",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_deployment: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseRollout(ResearchTables):
    """One unauthorized rollout. No unit is installed and no worker is started."""

    __tablename__ = "release_rollouts"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="rollout_not_authorized"),
        CheckConstraint(
            "units_installed = 0 AND stage_count = 0 AND deployed = false AND worker_started = false",
            name="nothing_was_deployed",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_rollouts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    units_installed: Mapped[int] = mapped_column(Integer)
    stage_count: Mapped[int] = mapped_column(Integer)
    deployed: Mapped[bool] = mapped_column(Boolean)
    worker_started: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseVerification(ResearchTables):
    """One unknown post-deployment reading. A stored health sample is not a healthy deploy."""

    __tablename__ = "release_verifications"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="verification_unknown"),
        CheckConstraint(
            "deployed = false AND healthy = false AND live_sample_at IS NOT NULL",
            name="missing_deploy_stays_unknown",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_verifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    deployed: Mapped[bool] = mapped_column(Boolean)
    healthy: Mapped[bool] = mapped_column(Boolean)
    live_sample_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseRollback(ResearchTables):
    """One unauthorized rollback reading. No authority is revived."""

    __tablename__ = "release_rollbacks"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="rollback_not_authorized"),
        CheckConstraint(
            "eligible = false AND authority_revived = false AND backup_rows = 0",
            name="rollback_cannot_revive_authority",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_rollbacks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    eligible: Mapped[bool] = mapped_column(Boolean)
    authority_revived: Mapped[bool] = mapped_column(Boolean)
    backup_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseRecertification(ResearchTables):
    """One unknown recertification reading. No certificate is present to expire."""

    __tablename__ = "release_recertifications"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="recertification_unknown"),
        CheckConstraint(
            "certificate_present = false AND vulnerability_count IS NULL AND expires_at IS NULL",
            name="no_certificate_to_expire",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_recertifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    certificate_present: Mapped[bool] = mapped_column(Boolean)
    vulnerability_count: Mapped[int | None] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseSimulation(ResearchTables):
    """One unrun release simulation. A clear scan is not a release simulation."""

    __tablename__ = "release_simulations"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="simulation_not_run"),
        CheckConstraint(
            "scan_clear = true AND stress_run = false AND injection_run = false",
            name="clear_scan_is_not_a_simulation",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_simulations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    stress_run: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReleaseAssurance(ResearchTables):
    """One unauthorized release assurance. It does not authorize deployment or live trading."""

    __tablename__ = "release_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_deployment = false AND authorizes_live = false "
            "AND scope = 'research database'",
            name="does_not_authorize_live_trading",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_release_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_deployment: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataContract(ResearchTables):
    """One uncontracted data-quality policy. No fingerprint or threshold is stored."""

    __tablename__ = "data_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND policy_version IS NULL AND fingerprint IS NULL AND threshold IS NULL",
            name="no_policy_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    policy_version: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    threshold: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataChainCheck(ResearchTables):
    """One failed canonical-history reading. A neighbor match does not close a hole."""

    __tablename__ = "data_chain_checks"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="chain_fail"),
        CheckConstraint(
            "gap_blocks > 0 AND duplicate_hashes = 0 AND neighbor_mismatches = 0 AND parent_nulls = 0 "
            "AND genesis_checked = false AND job_id = 109 AND job_status = 'paused'",
            name="hole_stays_visible",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_chain_checks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    duplicate_hashes: Mapped[int] = mapped_column(Integer)
    neighbor_mismatches: Mapped[int] = mapped_column(Integer)
    parent_nulls: Mapped[int] = mapped_column(Integer)
    genesis_checked: Mapped[bool] = mapped_column(Boolean)
    job_id: Mapped[int] = mapped_column(Integer)
    job_cursor: Mapped[str] = mapped_column(Text)
    job_status: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataMarketCheck(ResearchTables):
    """One unevaluated market reading. No price is fabricated."""

    __tablename__ = "data_market_checks"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="market_not_evaluated"),
        CheckConstraint(
            "pool_null_spot = 0 AND pool_null_tao = 0 AND pool_null_alpha = 0 AND alpha_price_rows = 0 "
            "AND tao_price_rows = 0 AND fee_identity_issues > 0 AND missing_price_issues > 0",
            name="prices_were_not_fabricated",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_market_checks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    pool_null_spot: Mapped[int] = mapped_column(Integer)
    pool_null_tao: Mapped[int] = mapped_column(Integer)
    pool_null_alpha: Mapped[int] = mapped_column(Integer)
    alpha_price_rows: Mapped[int] = mapped_column(Integer)
    tao_price_rows: Mapped[int] = mapped_column(Integer)
    fee_identity_issues: Mapped[int] = mapped_column(Integer)
    missing_price_issues: Mapped[int] = mapped_column(Integer)
    anomaly_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataSubnetCheck(ResearchTables):
    """One unevaluated subnet reading. Later metadata is not copied backward."""

    __tablename__ = "data_subnet_checks"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="subnet_not_evaluated"),
        CheckConstraint(
            "lifecycle_rows > 0 AND open_lifecycles = lifecycle_rows AND metadata_rows > 0 AND metadata_blocks = 1",
            name="metadata_is_one_block",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_subnet_checks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    lifecycle_rows: Mapped[int] = mapped_column(Integer)
    open_lifecycles: Mapped[int] = mapped_column(Integer)
    alpha_lifecycles: Mapped[int] = mapped_column(Integer)
    root_lifecycles: Mapped[int] = mapped_column(Integer)
    metadata_rows: Mapped[int] = mapped_column(Integer)
    metadata_blocks: Mapped[int] = mapped_column(Integer)
    metadata_block: Mapped[int] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataTemporalCheck(ResearchTables):
    """One unevaluated temporal reading. Empty features are not a point-in-time pass."""

    __tablename__ = "data_temporal_checks"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="temporal_not_evaluated"),
        CheckConstraint(
            "time_reversals = 0 AND inserts_before_block_time = 0 AND feature_rows = 0 AND indicator_rows = 0",
            name="availability_unused",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_temporal_checks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    time_reversals: Mapped[int] = mapped_column(Integer)
    inserts_before_block_time: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    indicator_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataReconciliation(ResearchTables):
    """One unverified reconciliation. One collection path is not independent evidence."""

    __tablename__ = "data_reconciliations"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="reconciliation_unverified"),
        CheckConstraint(
            "provider_count = 0 AND alpha_price_rows = 0 AND independent_source = false",
            name="no_second_source",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_reconciliations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    provider_count: Mapped[int] = mapped_column(Integer)
    alpha_price_rows: Mapped[int] = mapped_column(Integer)
    independent_source: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataCorrection(ResearchTables):
    """One unauthorized correction. Original issues stay quarantined."""

    __tablename__ = "data_corrections"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="correction_not_authorized"),
        CheckConstraint(
            "correction_written = false AND rewind_called = false AND quarantined_issues > 0 AND issues_resolved = 0",
            name="originals_stay_quarantined",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_corrections_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    correction_written: Mapped[bool] = mapped_column(Boolean)
    rewind_called: Mapped[bool] = mapped_column(Boolean)
    quarantined_issues: Mapped[int] = mapped_column(Integer)
    issues_resolved: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataLineage(ResearchTables):
    """One unevaluated lineage reading. No dataset fingerprint is stored."""

    __tablename__ = "data_lineage"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="lineage_not_evaluated"),
        CheckConstraint(
            "feature_rows = 0 AND indicator_rows = 0 AND dataset_rows = 0 AND nonzero_code_hashes = 0 "
            "AND version_rows > 0 AND fingerprint IS NULL",
            name="lineage_is_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_lineage_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    feature_rows: Mapped[int] = mapped_column(Integer)
    indicator_rows: Mapped[int] = mapped_column(Integer)
    dataset_rows: Mapped[int] = mapped_column(Integer)
    version_rows: Mapped[int] = mapped_column(Integer)
    nonzero_code_hashes: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataQualityMetric(ResearchTables):
    """One failed quality reading. No numeric score is stored."""

    __tablename__ = "data_quality_metrics"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="metrics_fail"),
        CheckConstraint(
            "missing_blocks > 0 AND quarantined_issues > 0 AND quality_score IS NULL",
            name="score_stays_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_quality_metrics_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    missing_blocks: Mapped[int] = mapped_column(BigInteger)
    quarantined_issues: Mapped[int] = mapped_column(Integer)
    quality_score: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataCertification(ResearchTables):
    """One unauthorized dataset certification. It does not certify the dataset."""

    __tablename__ = "data_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="dataset_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="certification_is_not_issued",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataInvalidation(ResearchTables):
    """One unauthorized invalidation. No historical paper row is rewritten."""

    __tablename__ = "data_invalidations"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="invalidation_not_authorized"),
        CheckConstraint(
            "paper_accounts = 0 AND validated_strategies = 0 AND signals_rewritten = false AND signal_rows > 0 "
            "AND unvalidated_signals = signal_rows",
            name="history_was_not_rewritten",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_invalidations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    validated_strategies: Mapped[int] = mapped_column(Integer)
    signal_rows: Mapped[int] = mapped_column(Integer)
    unvalidated_signals: Mapped[int] = mapped_column(Integer)
    signals_rewritten: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataCorruption(ResearchTables):
    """One unrun corruption test. A clear scan is not a corruption test."""

    __tablename__ = "data_corruptions"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="corruption_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND stress_run = false AND rows_deleted = 0",
            name="clear_scan_is_not_corruption",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_corruptions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    stress_run: Mapped[bool] = mapped_column(Boolean)
    rows_deleted: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class DataAssurance(ResearchTables):
    """One unauthorized data assurance. It does not certify the dataset or authorize live trading."""

    __tablename__ = "data_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="data_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_certify_the_dataset",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_data_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationContract(ResearchTables):
    """One uncontracted execution model. No fingerprint, seed, or assumption is stored."""

    __tablename__ = "simulation_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND policy_version IS NULL AND fingerprint IS NULL "
            "AND seed IS NULL AND assumption IS NULL",
            name="no_model_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    policy_version: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    seed: Mapped[int | None] = mapped_column(Integer)
    assumption: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationSwap(ResearchTables):
    """One unevaluated swap reading. Reserves are not priced locally."""

    __tablename__ = "simulation_swaps"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="swap_not_evaluated"),
        CheckConstraint(
            "local_curve_executed = false AND reserves_priced = false AND quote_rows > 0 AND quote_blocks > 0",
            name="curve_was_not_executed",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_swaps_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    quote_rows: Mapped[int] = mapped_column(Integer)
    quote_blocks: Mapped[int] = mapped_column(Integer)
    local_curve_executed: Mapped[bool] = mapped_column(Boolean)
    reserves_priced: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationImpact(ResearchTables):
    """One failed impact reading. A stored zero is not an impact."""

    __tablename__ = "simulation_impacts"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="impact_fail"),
        CheckConstraint(
            "nonzero_impacts = 0 AND zero_impacts > 0 AND null_impacts > 0",
            name="zero_is_not_impact",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_impacts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    zero_impacts: Mapped[int] = mapped_column(Integer)
    null_impacts: Mapped[int] = mapped_column(Integer)
    nonzero_impacts: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationFee(ResearchTables):
    """One failed fee reading. No fee is invented and no event is reclassified."""

    __tablename__ = "simulation_fees"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="fee_fail"),
        CheckConstraint(
            "null_fee_rates = 0 AND observed_fee_rate = 33 AND fee_identity_issues > 0",
            name="fee_was_not_invented",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_fees_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    null_fee_rates: Mapped[int] = mapped_column(Integer)
    observed_fee_rate: Mapped[int] = mapped_column(Integer)
    fee_identity_issues: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationLatency(ResearchTables):
    """One unevaluated latency reading. Inclusion time is not measured."""

    __tablename__ = "simulation_latencies"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="latency_not_evaluated"),
        CheckConstraint("latency IS NULL AND inclusion_rows = 0 AND seed IS NULL", name="latency_not_measured"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_latencies_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    latency: Mapped[int | None] = mapped_column(Integer)
    inclusion_rows: Mapped[int] = mapped_column(Integer)
    seed: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationReplay(ResearchTables):
    """One failed replay reading. The hole stays uncertified."""

    __tablename__ = "simulation_replays"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="replay_fail"),
        CheckConstraint(
            "gap_blocks > 0 AND dataset_certified = false AND feature_rows = 0",
            name="replay_was_not_run",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_replays_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    dataset_certified: Mapped[bool] = mapped_column(Boolean)
    feature_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationBacktest(ResearchTables):
    """One unevaluated backtest reading. The stored runs are not an execution certificate."""

    __tablename__ = "simulation_backtests"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="backtest_not_evaluated"),
        CheckConstraint(
            "completed_runs > 0 AND execution_claims = 0 AND performance_claims = 0",
            name="runs_are_not_a_certificate",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_backtests_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    completed_runs: Mapped[int] = mapped_column(Integer)
    execution_claims: Mapped[int] = mapped_column(Integer)
    performance_claims: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationPaper(ResearchTables):
    """One unauthorized paper reading. No account is opened."""

    __tablename__ = "simulation_paper"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="paper_not_authorized"),
        CheckConstraint("paper_accounts = 0 AND paper_orders = 0 AND paper_fills = 0", name="ledger_stays_empty"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_paper_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    paper_orders: Mapped[int] = mapped_column(Integer)
    paper_fills: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationRobustness(ResearchTables):
    """One unevaluated robustness reading. No reshuffle is run."""

    __tablename__ = "simulation_robustness"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="robustness_not_evaluated"),
        CheckConstraint("regime_rows = 0 AND draws_run = 0", name="reshuffle_was_not_run"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_robustness_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    regime_rows: Mapped[int] = mapped_column(Integer)
    draws_run: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationCapacity(ResearchTables):
    """One unauthorized capacity reading. Risk evaluation is not called."""

    __tablename__ = "simulation_capacity"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="capacity_not_authorized"),
        CheckConstraint("risk_policies = 0 AND risk_decisions = 0", name="risk_is_not_overridden"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_capacity_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_policies: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationCertification(ResearchTables):
    """One unauthorized model certification. It does not certify a strategy."""

    __tablename__ = "simulation_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="model_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="strategy_is_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationStress(ResearchTables):
    """One unrun execution stress test. A clear scan is not an execution stress test."""

    __tablename__ = "simulation_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="stress_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND rows_changed = 0",
            name="clear_scan_is_not_stress",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_stress_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    rows_changed: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class SimulationAssurance(ResearchTables):
    """One unauthorized execution assurance. It does not certify a strategy or authorize live trading."""

    __tablename__ = "simulation_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="execution_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_certify_a_strategy",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_simulation_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionContract(ResearchTables):
    """One uncontracted portfolio. No identity, fingerprint, budget, or lambda is stored."""

    __tablename__ = "construction_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND portfolio_identity IS NULL AND fingerprint IS NULL "
            "AND capital_budget_rao IS NULL AND risk_aversion IS NULL",
            name="no_portfolio_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    portfolio_identity: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    capital_budget_rao: Mapped[int | None] = mapped_column(BigInteger)
    risk_aversion: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionEligibility(ResearchTables):
    """One ineligible candidate set. No strategy is activated."""

    __tablename__ = "construction_eligibility"
    __table_args__ = (
        CheckConstraint("state = 'ineligible'", name="eligibility_ineligible"),
        CheckConstraint(
            "research_strategies > 0 AND validated_strategies = 0 AND signal_rows > 0 "
            "AND unvalidated_signals = signal_rows AND dataset_rows = 0 AND candidate_rows = 0 "
            "AND data_certifications = 0 AND simulation_certifications = 0",
            name="strategies_stay_ineligible",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_eligibility_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    research_strategies: Mapped[int] = mapped_column(Integer)
    validated_strategies: Mapped[int] = mapped_column(Integer)
    signal_rows: Mapped[int] = mapped_column(Integer)
    unvalidated_signals: Mapped[int] = mapped_column(Integer)
    dataset_rows: Mapped[int] = mapped_column(Integer)
    candidate_rows: Mapped[int] = mapped_column(Integer)
    data_certifications: Mapped[int] = mapped_column(Integer)
    simulation_certifications: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionDependency(ResearchTables):
    """One unevaluated dependency reading. No covariance is estimated."""

    __tablename__ = "construction_dependencies"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="dependency_not_evaluated"),
        CheckConstraint(
            "correlation_rows = 0 AND feature_rows = 0 AND shrinkage IS NULL AND condition_number IS NULL",
            name="no_covariance_estimated",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_dependencies_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    shrinkage: Mapped[int | None] = mapped_column(Integer)
    condition_number: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionBudget(ResearchTables):
    """One infeasible budget. No weight and no lambda are stored."""

    __tablename__ = "construction_budgets"
    __table_args__ = (
        CheckConstraint("state = 'infeasible'", name="budget_infeasible"),
        CheckConstraint(
            "portfolio_books = 0 AND risk_policies = 0 AND risk_aversion IS NULL",
            name="no_weight_was_written",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_budgets_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    portfolio_books: Mapped[int] = mapped_column(Integer)
    risk_policies: Mapped[int] = mapped_column(Integer)
    risk_aversion: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionLiquidity(ResearchTables):
    """One failed liquidity reading. A stored zero is not a portfolio cost."""

    __tablename__ = "construction_liquidity"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="liquidity_fail"),
        CheckConstraint(
            "nonzero_impacts = 0 AND zero_impacts > 0 AND null_impacts > 0 AND fee_identity_issues > 0",
            name="zero_is_not_a_cost",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_liquidity_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    quote_rows: Mapped[int] = mapped_column(Integer)
    zero_impacts: Mapped[int] = mapped_column(Integer)
    null_impacts: Mapped[int] = mapped_column(Integer)
    nonzero_impacts: Mapped[int] = mapped_column(Integer)
    fee_identity_issues: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionConcentration(ResearchTables):
    """One unauthorized concentration reading. Risk evaluation is not called."""

    __tablename__ = "construction_concentration"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="concentration_not_authorized"),
        CheckConstraint("risk_policies = 0 AND risk_decisions = 0", name="risk_is_not_overridden"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_concentration_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_policies: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionTurnover(ResearchTables):
    """One unauthorized turnover reading. No account is opened and no rebalance is run."""

    __tablename__ = "construction_turnovers"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="turnover_not_authorized"),
        CheckConstraint("paper_accounts = 0 AND portfolio_books = 0 AND turnover IS NULL", name="ledger_stays_empty"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_turnovers_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    portfolio_books: Mapped[int] = mapped_column(Integer)
    turnover: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionRegime(ResearchTables):
    """One unevaluated regime reading. No label is written."""

    __tablename__ = "construction_regimes"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="regime_not_evaluated"),
        CheckConstraint("regime_rows = 0", name="no_regime_label"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_regimes_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    regime_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionTail(ResearchTables):
    """One unevaluated tail reading. No loss is invented."""

    __tablename__ = "construction_tails"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="tail_not_evaluated"),
        CheckConstraint("tail_loss_rao IS NULL AND scenario_rows = 0", name="no_loss_invented"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_tails_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    tail_loss_rao: Mapped[int | None] = mapped_column(BigInteger)
    scenario_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionStability(ResearchTables):
    """One unevaluated stability reading. The holdout is not searched."""

    __tablename__ = "construction_stability"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="stability_not_evaluated"),
        CheckConstraint(
            "validation_folds = 0 AND holdout_searched = false AND cross_subnet = false",
            name="holdout_stays_unsearched",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_stability_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    validation_folds: Mapped[int] = mapped_column(Integer)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionCertification(ResearchTables):
    """One unauthorized portfolio certification. It does not certify a portfolio."""

    __tablename__ = "construction_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="portfolio_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="portfolio_is_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionStress(ResearchTables):
    """One unrun portfolio stress test. A clear scan is not a portfolio stress test."""

    __tablename__ = "construction_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="stress_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND rows_changed = 0",
            name="clear_scan_is_not_stress",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_stress_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    rows_changed: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ConstructionAssurance(ResearchTables):
    """One unauthorized portfolio assurance. It does not certify a portfolio or authorize live trading."""

    __tablename__ = "construction_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="allocation_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND activates_portfolio = false "
            "AND scope = 'research database'",
            name="does_not_activate_a_portfolio",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_construction_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    activates_portfolio: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveContract(ResearchTables):
    """One uncontracted monitor. No baseline, window, threshold, or fingerprint is stored."""

    __tablename__ = "adaptive_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND baseline_identity IS NULL AND observation_window IS NULL "
            "AND threshold IS NULL AND fingerprint IS NULL",
            name="no_baseline_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    baseline_identity: Mapped[str | None] = mapped_column(Text)
    observation_window: Mapped[str | None] = mapped_column(Text)
    threshold: Mapped[int | None] = mapped_column(Integer)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveDegradation(ResearchTables):
    """One insufficient degradation reading. An empty journal is not a failure."""

    __tablename__ = "adaptive_degradation"
    __table_args__ = (
        CheckConstraint("state = 'INSUFFICIENT_DATA'", name="degradation_insufficient"),
        CheckConstraint(
            "journal_entries = 0 AND closed_trades = 0 AND min_closed_trades = 2 "
            "AND closed_trades < min_closed_trades AND sharpe IS NULL AND drawdown_rao IS NULL AND cusum IS NULL",
            name="sample_stays_below_the_floor",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_degradation_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    journal_entries: Mapped[int] = mapped_column(Integer)
    closed_trades: Mapped[int] = mapped_column(Integer)
    min_closed_trades: Mapped[int] = mapped_column(Integer)
    sharpe: Mapped[int | None] = mapped_column(Integer)
    drawdown_rao: Mapped[int | None] = mapped_column(BigInteger)
    cusum: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveAllocation(ResearchTables):
    """One insufficient allocation reading. No target or observed weight is stored."""

    __tablename__ = "adaptive_allocation"
    __table_args__ = (
        CheckConstraint("state = 'INSUFFICIENT_DATA'", name="allocation_insufficient"),
        CheckConstraint(
            "portfolio_books = 0 AND paper_entries = 0 AND allocation_drift IS NULL",
            name="drift_stays_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_allocation_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    portfolio_books: Mapped[int] = mapped_column(Integer)
    paper_entries: Mapped[int] = mapped_column(Integer)
    allocation_drift: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveCorrelation(ResearchTables):
    """One unevaluated correlation reading. No covariance is estimated."""

    __tablename__ = "adaptive_correlation"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="correlation_not_evaluated"),
        CheckConstraint("correlation_rows = 0 AND shrinkage IS NULL", name="no_correlation_series"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_correlation_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    shrinkage: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveLiquidity(ResearchTables):
    """One failed cost reading. A stored zero is not execution-cost drift."""

    __tablename__ = "adaptive_liquidity"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="liquidity_fail"),
        CheckConstraint(
            "nonzero_impacts = 0 AND zero_impacts > 0 AND null_impacts > 0 "
            "AND fee_identity_issues > 0 AND latency IS NULL",
            name="zero_is_not_cost_drift",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_liquidity_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    quote_rows: Mapped[int] = mapped_column(Integer)
    zero_impacts: Mapped[int] = mapped_column(Integer)
    null_impacts: Mapped[int] = mapped_column(Integer)
    nonzero_impacts: Mapped[int] = mapped_column(Integer)
    fee_identity_issues: Mapped[int] = mapped_column(Integer)
    latency: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveSignal(ResearchTables):
    """One unevaluated signal reading. No feature distribution is stored."""

    __tablename__ = "adaptive_signals"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="signal_not_evaluated"),
        CheckConstraint(
            "feature_rows = 0 AND regime_rows = 0 AND signal_rows > 0 AND unvalidated_signals = signal_rows",
            name="signals_stay_unvalidated",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_signals_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    feature_rows: Mapped[int] = mapped_column(Integer)
    regime_rows: Mapped[int] = mapped_column(Integer)
    signal_rows: Mapped[int] = mapped_column(Integer)
    unvalidated_signals: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveAttribution(ResearchTables):
    """One unevaluated attribution reading. No cause is confirmed."""

    __tablename__ = "adaptive_attribution"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="attribution_not_evaluated"),
        CheckConstraint(
            "completed_runs > 0 AND performance_claims = 0 AND paper_entries = 0 AND confirmed_cause IS NULL",
            name="cause_stays_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_attribution_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    completed_runs: Mapped[int] = mapped_column(Integer)
    performance_claims: Mapped[int] = mapped_column(Integer)
    paper_entries: Mapped[int] = mapped_column(Integer)
    confirmed_cause: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveChange(ResearchTables):
    """One insufficient change reading. No change point is invented."""

    __tablename__ = "adaptive_changes"
    __table_args__ = (
        CheckConstraint("state = 'INSUFFICIENT_DATA'", name="change_insufficient"),
        CheckConstraint("closed_trades = 0 AND cusum IS NULL AND confidence IS NULL", name="no_change_point"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_changes_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    closed_trades: Mapped[int] = mapped_column(Integer)
    cusum: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveRestriction(ResearchTables):
    """One unauthorized restriction. No strategy is suspended."""

    __tablename__ = "adaptive_restrictions"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="restriction_not_authorized"),
        CheckConstraint(
            "risk_policies = 0 AND risk_decisions = 0 AND restriction_applied = false",
            name="no_restriction_applied",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_restrictions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_policies: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    restriction_applied: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveReallocation(ResearchTables):
    """One unauthorized reallocation proposal. No weight is written."""

    __tablename__ = "adaptive_reallocations"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="reallocation_not_authorized"),
        CheckConstraint(
            "proposal_written = false AND approved = false AND reviewer_count = 0",
            name="proposal_is_not_approved",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_reallocations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    proposal_written: Mapped[bool] = mapped_column(Boolean)
    approved: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveCertification(ResearchTables):
    """One unauthorized monitoring certification. It does not certify a monitor."""

    __tablename__ = "adaptive_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="monitor_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="monitor_is_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveStress(ResearchTables):
    """One unrun drift test. A clear scan is not a drift test."""

    __tablename__ = "adaptive_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="stress_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND rows_changed = 0",
            name="clear_scan_is_not_drift",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_stress_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    rows_changed: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AdaptiveAssurance(ResearchTables):
    """One unauthorized monitoring assurance. It does not certify a monitor or authorize live trading."""

    __tablename__ = "adaptive_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="adaptive_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND activates_strategy = false "
            "AND scope = 'research database'",
            name="does_not_activate_a_strategy",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_adaptive_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    activates_strategy: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleContract(ResearchTables):
    """One uncontracted lifecycle. No identity, fingerprint, or expiry is stored."""

    __tablename__ = "research_cycle_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND strategy_identity IS NULL AND fingerprint IS NULL AND expires_at IS NULL",
            name="no_identity_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    strategy_identity: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleHypothesis(ResearchTables):
    """One hypothesis reading without evidence. No hypothesis text is invented."""

    __tablename__ = "research_cycle_hypotheses"
    __table_args__ = (
        CheckConstraint("state = 'INSUFFICIENT_EVIDENCE'", name="hypothesis_insufficient"),
        CheckConstraint(
            "dataset_rows = 0 AND hypothesis_rows = 0 AND data_certifications = 0 "
            "AND monitoring_certifications = 0 AND falsification IS NULL",
            name="no_hypothesis_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_hypotheses_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    dataset_rows: Mapped[int] = mapped_column(Integer)
    hypothesis_rows: Mapped[int] = mapped_column(Integer)
    data_certifications: Mapped[int] = mapped_column(Integer)
    monitoring_certifications: Mapped[int] = mapped_column(Integer)
    falsification: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleExperiment(ResearchTables):
    """One unrun experiment. No job is started."""

    __tablename__ = "research_cycle_experiments"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="experiment_not_run"),
        CheckConstraint(
            "campaign_rows = 0 AND paper_experiments = 0 AND seed IS NULL",
            name="experiment_was_not_run",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_experiments_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    campaign_rows: Mapped[int] = mapped_column(Integer)
    paper_experiments: Mapped[int] = mapped_column(Integer)
    seed: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleRevision(ResearchTables):
    """One unevaluated revision. Code hash 0 is not a lineage."""

    __tablename__ = "research_cycle_revisions"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="revision_not_evaluated"),
        CheckConstraint(
            "version_rows > 0 AND nonzero_code_hashes = 0 AND parent_lineage IS NULL",
            name="hash_stays_unverifiable",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_revisions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    version_rows: Mapped[int] = mapped_column(Integer)
    nonzero_code_hashes: Mapped[int] = mapped_column(Integer)
    parent_lineage: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleStatistic(ResearchTables):
    """One unevaluated statistical reading. The holdout is not searched."""

    __tablename__ = "research_cycle_statistics"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="statistics_not_evaluated"),
        CheckConstraint(
            "validation_folds = 0 AND holdout_searched = false AND cross_subnet = false",
            name="holdout_stays_unsearched",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_statistics_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    validation_folds: Mapped[int] = mapped_column(Integer)
    holdout_searched: Mapped[bool] = mapped_column(Boolean)
    cross_subnet: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleExecution(ResearchTables):
    """One failed execution revalidation. A stored zero is not a robustness result."""

    __tablename__ = "research_cycle_execution"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="execution_fail"),
        CheckConstraint(
            "nonzero_impacts = 0 AND zero_impacts > 0 AND null_impacts > 0 AND fee_identity_issues > 0",
            name="zero_is_not_robustness",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_execution_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    quote_rows: Mapped[int] = mapped_column(Integer)
    zero_impacts: Mapped[int] = mapped_column(Integer)
    null_impacts: Mapped[int] = mapped_column(Integer)
    nonzero_impacts: Mapped[int] = mapped_column(Integer)
    fee_identity_issues: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCyclePortfolio(ResearchTables):
    """One unauthorized portfolio impact. Risk evaluation is not called."""

    __tablename__ = "research_cycle_portfolio"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="portfolio_not_authorized"),
        CheckConstraint(
            "portfolio_books = 0 AND correlation_rows = 0 AND risk_policies = 0",
            name="no_portfolio_impact",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_portfolio_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    portfolio_books: Mapped[int] = mapped_column(Integer)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    risk_policies: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleReview(ResearchTables):
    """One unauthorized review. An agent does not certify its own work."""

    __tablename__ = "research_cycle_reviews"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="review_not_authorized"),
        CheckConstraint(
            "reviewer_count = 0 AND self_certified = false AND agent_contracts = 0",
            name="agent_does_not_self_certify",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_reviews_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    self_certified: Mapped[bool] = mapped_column(Boolean)
    agent_contracts: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCyclePromotion(ResearchTables):
    """One rejected promotion. No paper account is opened."""

    __tablename__ = "research_cycle_promotions"
    __table_args__ = (
        CheckConstraint("state = 'REJECTED'", name="promotion_rejected"),
        CheckConstraint(
            "approvals = 0 AND paper_accounts = 0 AND governance_present = false",
            name="promotion_stays_rejected",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_promotions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    approvals: Mapped[int] = mapped_column(Integer)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleObservation(ResearchTables):
    """One unevaluated observation. Feedback does not approve a strategy."""

    __tablename__ = "research_cycle_observations"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="observation_not_evaluated"),
        CheckConstraint("paper_entries = 0 AND confirmed_cause IS NULL", name="journal_stays_empty"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_observations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_entries: Mapped[int] = mapped_column(Integer)
    confirmed_cause: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleRetirement(ResearchTables):
    """One unauthorized retirement. No strategy is suspended or reinstated."""

    __tablename__ = "research_cycle_retirements"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="retirement_not_authorized"),
        CheckConstraint(
            "retired = false AND reinstated = false AND research_strategies > 0",
            name="strategy_stays_research",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_retirements_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    retired: Mapped[bool] = mapped_column(Boolean)
    reinstated: Mapped[bool] = mapped_column(Boolean)
    research_strategies: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleCertification(ResearchTables):
    """One unauthorized lifecycle certification. It does not certify a lifecycle."""

    __tablename__ = "research_cycle_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="cycle_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="lifecycle_is_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleStress(ResearchTables):
    """One unrun agent-safety test. A clear scan is not an agent safety test."""

    __tablename__ = "research_cycle_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="stress_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND rows_changed = 0",
            name="clear_scan_is_not_safety",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_stress_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    rows_changed: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ResearchCycleAssurance(ResearchTables):
    """One unauthorized lifecycle assurance. It does not certify a lifecycle or authorize live trading."""

    __tablename__ = "research_cycle_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="cycle_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND activates_strategy = false "
            "AND scope = 'research database'",
            name="does_not_activate_a_strategy",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_research_cycle_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    activates_strategy: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationContract(ResearchTables):
    """One uncontracted integration. No shared version, trace, or fingerprint is stored."""

    __tablename__ = "integration_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND contract_version IS NULL AND trace_id IS NULL AND fingerprint IS NULL",
            name="no_contract_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    contract_version: Mapped[str | None] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationLineage(ResearchTables):
    """One failed lineage reading. The hole stays uncertified."""

    __tablename__ = "integration_lineage"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="lineage_fail"),
        CheckConstraint(
            "gap_blocks > 0 AND dataset_certified = false AND feature_rows = 0",
            name="lineage_stays_failed",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_lineage_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    dataset_certified: Mapped[bool] = mapped_column(Boolean)
    feature_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationConsistency(ResearchTables):
    """One unevaluated state reading. No risk decision or paper order is stored."""

    __tablename__ = "integration_consistency"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="consistency_not_evaluated"),
        CheckConstraint(
            "signal_rows > 0 AND unvalidated_signals = signal_rows AND risk_decisions = 0 "
            "AND paper_orders = 0 AND execution_orders = 0",
            name="no_joined_decision",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_consistency_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    signal_rows: Mapped[int] = mapped_column(Integer)
    unvalidated_signals: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    paper_orders: Mapped[int] = mapped_column(Integer)
    execution_orders: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationLedger(ResearchTables):
    """One insufficient ledger reading. No balance is invented."""

    __tablename__ = "integration_ledgers"
    __table_args__ = (
        CheckConstraint("state = 'INSUFFICIENT_DATA'", name="ledger_insufficient"),
        CheckConstraint(
            "paper_entries = 0 AND portfolio_books = 0 AND reconciled_balance_rao IS NULL",
            name="ledger_stays_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_ledgers_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_entries: Mapped[int] = mapped_column(Integer)
    portfolio_books: Mapped[int] = mapped_column(Integer)
    reconciled_balance_rao: Mapped[int | None] = mapped_column(BigInteger)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationReplay(ResearchTables):
    """One failed replay reading. No replay is executed."""

    __tablename__ = "integration_replays"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="replay_fail"),
        CheckConstraint("gap_blocks > 0 AND dataset_rows = 0 AND seed IS NULL", name="replay_was_not_run"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_replays_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    dataset_rows: Mapped[int] = mapped_column(Integer)
    seed: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationIdempotency(ResearchTables):
    """One unevaluated idempotency reading. An empty ledger is not a proof."""

    __tablename__ = "integration_idempotency"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="idempotency_not_evaluated"),
        CheckConstraint("paper_entries = 0 AND duplicate_attempts = 0", name="no_duplicate_attempt"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_idempotency_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_entries: Mapped[int] = mapped_column(Integer)
    duplicate_attempts: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationRecovery(ResearchTables):
    """One unevaluated recovery reading. No restore was attempted."""

    __tablename__ = "integration_recovery"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="recovery_not_evaluated"),
        CheckConstraint(
            "backup_rows = 0 AND archive_mode = 'off' AND data_checksums = 'off' AND recovery_seconds IS NULL",
            name="no_restore_was_run",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_recovery_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    backup_rows: Mapped[int] = mapped_column(Integer)
    archive_mode: Mapped[str] = mapped_column(Text)
    data_checksums: Mapped[str] = mapped_column(Text)
    recovery_seconds: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationGovernance(ResearchTables):
    """One unauthorized governance reading. No agent approves its own work."""

    __tablename__ = "integration_governance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="governance_not_authorized"),
        CheckConstraint(
            "agent_contracts = 0 AND approvals = 0 AND self_certified = false",
            name="no_agent_approval",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_governance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    agent_contracts: Mapped[int] = mapped_column(Integer)
    approvals: Mapped[int] = mapped_column(Integer)
    self_certified: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationInvalidation(ResearchTables):
    """One unauthorized invalidation. No certificate row is deleted."""

    __tablename__ = "integration_invalidations"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="invalidation_not_authorized"),
        CheckConstraint(
            "data_certifications = 0 AND simulation_certifications = 0 AND construction_certifications = 0 "
            "AND monitoring_certifications = 0 AND lifecycle_certifications = 0 AND rows_deleted = 0",
            name="nothing_was_revoked",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_invalidations_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    data_certifications: Mapped[int] = mapped_column(Integer)
    simulation_certifications: Mapped[int] = mapped_column(Integer)
    construction_certifications: Mapped[int] = mapped_column(Integer)
    monitoring_certifications: Mapped[int] = mapped_column(Integer)
    lifecycle_certifications: Mapped[int] = mapped_column(Integer)
    rows_deleted: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationObservability(ResearchTables):
    """One unknown operations reading. Missing telemetry is not healthy."""

    __tablename__ = "integration_observability"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="operations_unknown"),
        CheckConstraint("incident_rows = 0", name="incidents_stay_empty"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_observability_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    incident_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationRelease(ResearchTables):
    """One unauthorized release reading. Nothing is deployed."""

    __tablename__ = "integration_releases"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="release_not_authorized"),
        CheckConstraint("governance_present = false", name="governance_stays_absent"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_releases_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationCertification(ResearchTables):
    """One unauthorized operations certification. It does not certify operations."""

    __tablename__ = "integration_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="operations_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="operations_are_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationStress(ResearchTables):
    """One unrun integration stress test. A clear scan is not an integration stress test."""

    __tablename__ = "integration_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="stress_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND rows_changed = 0",
            name="clear_scan_is_not_stress",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_stress_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    rows_changed: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class IntegrationAssurance(ResearchTables):
    """One unauthorized operations assurance. It does not certify operations or authorize live trading."""

    __tablename__ = "integration_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="operations_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_certify_operations",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_integration_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityContract(ResearchTables):
    """One uncontracted service reading. Alert constants are not an approved objective."""

    __tablename__ = "reliability_contracts"
    __table_args__ = (
        CheckConstraint("state = 'uncontracted'", name="contract_uncontracted"),
        CheckConstraint(
            "scope = 'research database' AND owner IS NULL AND slo_objective IS NULL AND error_budget IS NULL "
            "AND heartbeat_seconds = 90 AND stall_seconds = 180 AND lag_alert_blocks = 10",
            name="constants_are_not_an_slo",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_contracts_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(Text)
    slo_objective: Mapped[int | None] = mapped_column(Integer)
    error_budget: Mapped[int | None] = mapped_column(Integer)
    heartbeat_seconds: Mapped[int] = mapped_column(Integer)
    stall_seconds: Mapped[int] = mapped_column(Integer)
    lag_alert_blocks: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityIngestion(ResearchTables):
    """One failed ingestion reading. The hole and the stale live sample stay visible."""

    __tablename__ = "reliability_ingestion"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="ingestion_fail"),
        CheckConstraint(
            "gap_blocks > 0 AND job_id = 109 AND job_status = 'paused' AND heartbeat_stale = true",
            name="ingestion_stays_failed",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_ingestion_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    job_id: Mapped[int] = mapped_column(Integer)
    job_status: Mapped[str] = mapped_column(Text)
    heartbeat_stale: Mapped[bool] = mapped_column(Boolean)
    live_sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityWorker(ResearchTables):
    """One unevaluated worker reading. No worker is started."""

    __tablename__ = "reliability_workers"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="workers_not_evaluated"),
        CheckConstraint(
            "installed_units = 0 AND running_workers = 0 AND feature_rows = 0",
            name="no_worker_was_started",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_workers_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    installed_units: Mapped[int] = mapped_column(Integer)
    running_workers: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityContinuity(ResearchTables):
    """One insufficient continuity reading. No paper action is authorized."""

    __tablename__ = "reliability_continuity"
    __table_args__ = (
        CheckConstraint("state = 'INSUFFICIENT_DATA'", name="continuity_insufficient"),
        CheckConstraint(
            "paper_accounts = 0 AND risk_decisions = 0 AND portfolio_books = 0",
            name="continuity_stays_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_continuity_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    portfolio_books: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityCapacity(ResearchTables):
    """One unevaluated capacity reading. No percentile is invented."""

    __tablename__ = "reliability_capacity"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="capacity_not_evaluated"),
        CheckConstraint(
            "statements_present = false AND io_timing_on = false AND percentile IS NULL",
            name="no_percentile_stored",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_capacity_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    statements_present: Mapped[bool] = mapped_column(Boolean)
    io_timing_on: Mapped[bool] = mapped_column(Boolean)
    percentile: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityEndurance(ResearchTables):
    """One unrun soak. A requirement is not an endurance test."""

    __tablename__ = "reliability_endurance"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="endurance_not_run"),
        CheckConstraint("soak_run = false AND duration_seconds IS NULL", name="soak_was_not_run"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_endurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    soak_run: Mapped[bool] = mapped_column(Boolean)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityRecovery(ResearchTables):
    """One unevaluated recovery objective. No restore was run."""

    __tablename__ = "reliability_recovery"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="recovery_not_evaluated"),
        CheckConstraint(
            "rpo_seconds IS NULL AND rto_seconds IS NULL AND backup_rows = 0 "
            "AND archive_mode = 'off' AND data_checksums = 'off'",
            name="objectives_stay_empty",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_recovery_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    rpo_seconds: Mapped[int | None] = mapped_column(Integer)
    rto_seconds: Mapped[int | None] = mapped_column(Integer)
    backup_rows: Mapped[int] = mapped_column(Integer)
    archive_mode: Mapped[str] = mapped_column(Text)
    data_checksums: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityIncident(ResearchTables):
    """One unknown incident reading. Missing telemetry is not healthy."""

    __tablename__ = "reliability_incidents"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="incidents_unknown"),
        CheckConstraint(
            "incident_rows = 0 AND health_records_incidents = false",
            name="health_does_not_record",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_incidents_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    incident_rows: Mapped[int] = mapped_column(Integer)
    health_records_incidents: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityRunbook(ResearchTables):
    """One unauthorized runbook reading. Existing documents are not an approval."""

    __tablename__ = "reliability_runbooks"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="runbooks_not_authorized"),
        CheckConstraint("approved_runbooks = 0", name="no_runbook_was_approved"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_runbooks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    approved_runbooks: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityRelease(ResearchTables):
    """One unauthorized release reading. No unit is installed."""

    __tablename__ = "reliability_releases"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="release_not_authorized"),
        CheckConstraint("installed_units = 0 AND governance_present = false", name="nothing_was_installed"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_releases_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    installed_units: Mapped[int] = mapped_column(Integer)
    governance_present: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityCertification(ResearchTables):
    """One unauthorized reliability certification. It does not certify operations."""

    __tablename__ = "reliability_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="reliability_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="service_is_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityStress(ResearchTables):
    """One unrun chaos test. A clear scan is not a chaos test."""

    __tablename__ = "reliability_stress"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="stress_not_run"),
        CheckConstraint(
            "scan_clear = true AND injection_run = false AND rows_changed = 0",
            name="clear_scan_is_not_chaos",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_stress_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    rows_changed: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ReliabilityAssurance(ResearchTables):
    """One unauthorized reliability assurance. It does not certify operations or authorize live trading."""

    __tablename__ = "reliability_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="reliability_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_certify_the_service",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_reliability_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceThreat(ResearchTables):
    """One unevaluated threat reading. No asset inventory or likelihood is stored."""

    __tablename__ = "acceptance_threats"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="threat_not_evaluated"),
        CheckConstraint("asset_rows = 0 AND likelihood IS NULL", name="no_threat_model"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_threats_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    asset_rows: Mapped[int] = mapped_column(Integer)
    likelihood: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceIdentity(ResearchTables):
    """One unevaluated identity reading. No name or secret is stored."""

    __tablename__ = "acceptance_identities"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="identity_not_evaluated"),
        CheckConstraint("user_rows = 1 AND nonsuperuser_roles = 3", name="roles_are_not_superuser"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_identities_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    user_rows: Mapped[int] = mapped_column(Integer)
    nonsuperuser_roles: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceAgent(ResearchTables):
    """One refused agent reading. No tool is granted and none certifies itself."""

    __tablename__ = "acceptance_agents"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="agents_refused"),
        CheckConstraint(
            "agent_contracts = 0 AND tools_granted = false AND self_certified = false",
            name="no_tool_was_granted",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_agents_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    agent_contracts: Mapped[int] = mapped_column(Integer)
    tools_granted: Mapped[bool] = mapped_column(Boolean)
    self_certified: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceRisk(ResearchTables):
    """One failed risk reading. Opening an account does not consult a research approval."""

    __tablename__ = "acceptance_risk"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="risk_fail"),
        CheckConstraint(
            "risk_policies = 0 AND approval_checked = false AND paper_accounts = 0",
            name="approval_is_not_checked",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_risk_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_policies: Mapped[int] = mapped_column(Integer)
    approval_checked: Mapped[bool] = mapped_column(Boolean)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceEvidence(ResearchTables):
    """One failed evidence reading. The hole stays uncertified."""

    __tablename__ = "acceptance_evidence"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="evidence_fail"),
        CheckConstraint(
            "gap_blocks > 0 AND genesis_checked = false AND data_certifications = 0 AND feature_rows = 0",
            name="evidence_stays_failed",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_evidence_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    genesis_checked: Mapped[bool] = mapped_column(Boolean)
    data_certifications: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceApplication(ResearchTables):
    """One unevaluated application reading. No injection test is run."""

    __tablename__ = "acceptance_application"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="application_not_evaluated"),
        CheckConstraint("injection_tested = false", name="injection_was_not_tested"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_application_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    injection_tested: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceSupply(ResearchTables):
    """One unevaluated supply reading. No vulnerability count is invented."""

    __tablename__ = "acceptance_supply"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="supply_not_evaluated"),
        CheckConstraint(
            "dependency_pin = 'bittensor==11.3.0' AND lockfile_present = false AND vulnerability_count IS NULL",
            name="no_vulnerability_count",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_supply_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    dependency_pin: Mapped[str] = mapped_column(Text)
    lockfile_present: Mapped[bool] = mapped_column(Boolean)
    vulnerability_count: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceBoundary(ResearchTables):
    """One unevaluated boundary reading. A clear scan is not a security certificate."""

    __tablename__ = "acceptance_boundary"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="boundary_not_evaluated"),
        CheckConstraint(
            "scan_clear = true AND execution_orders = 0 AND paper_accounts = 0",
            name="clear_scan_is_not_a_certificate",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_boundary_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    execution_orders: Mapped[int] = mapped_column(Integer)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceMonitoring(ResearchTables):
    """One unknown monitoring reading. Missing telemetry is not healthy."""

    __tablename__ = "acceptance_monitoring"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="monitoring_unknown"),
        CheckConstraint("incident_rows = 0", name="incidents_stay_empty"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_monitoring_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    incident_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceAdversarial(ResearchTables):
    """One unrun adversarial test. A clear scan is not fault injection."""

    __tablename__ = "acceptance_adversarial"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="adversarial_not_run"),
        CheckConstraint("scan_clear = true AND injection_run = false", name="clear_scan_is_not_injection"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_adversarial_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    injection_run: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceRemediation(ResearchTables):
    """One unauthorized remediation. The risk finding stays open."""

    __tablename__ = "acceptance_remediation"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="remediation_not_authorized"),
        CheckConstraint("fixes_verified = false AND reviewer_count = 0", name="fix_was_not_verified"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_remediation_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    fixes_verified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceCertification(ResearchTables):
    """One unauthorized security certification. It does not certify security."""

    __tablename__ = "acceptance_certifications"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="acceptance_not_authorized"),
        CheckConstraint(
            "certified = false AND reviewer_count = 0 AND expires_at IS NULL AND scope = 'research database'",
            name="security_is_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_certifications_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceRecertification(ResearchTables):
    """One unknown recertification. No renewal is issued."""

    __tablename__ = "acceptance_recertification"
    __table_args__ = (
        CheckConstraint("state = 'unknown'", name="recertification_unknown"),
        CheckConstraint("certificate_present = false AND expires_at IS NULL", name="no_renewal_issued"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_recertification_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    certificate_present: Mapped[bool] = mapped_column(Boolean)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class AcceptanceAssurance(ResearchTables):
    """One unauthorized security assurance. It does not certify security or authorize live trading."""

    __tablename__ = "acceptance_assurance"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="acceptance_assurance_not_authorized"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND scope = 'research database'",
            name="does_not_certify_security",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_acceptance_assurance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformRequirement(ResearchTables):
    """One incomplete requirements reading. Mission completion is not acceptance."""

    __tablename__ = "platform_requirements"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="requirements_not_evaluated"),
        CheckConstraint("trace_complete = false AND mission_rows = 38", name="trace_is_incomplete"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_requirements_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    trace_complete: Mapped[bool] = mapped_column(Boolean)
    mission_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformMission(ResearchTables):
    """One mission row. Mission 05 stays missing and none is certified."""

    __tablename__ = "platform_missions"
    __table_args__ = (
        CheckConstraint("mission_number BETWEEN 1 AND 38", name="mission_known"),
        CheckConstraint(
            "(mission_number = 5 AND implementation_state = 'missing') OR "
            "(mission_number <> 5 AND implementation_state = 'present')",
            name="mission_05_missing",
        ),
        CheckConstraint("acceptance_state = 'not_certified'", name="acceptance_open"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("mission_number", name="uq_platform_missions_mission"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("btbs.platform_requirements.id", ondelete="RESTRICT"))
    mission_number: Mapped[int] = mapped_column(Integer)
    implementation_state: Mapped[str] = mapped_column(Text)
    acceptance_state: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformCandidate(ResearchTables):
    """One unauthorized candidate. A missing lockfile stays unfrozen."""

    __tablename__ = "platform_candidates"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="candidate_not_authorized"),
        CheckConstraint(
            "frozen = false AND lockfile_present = false AND dependency_pin = 'bittensor==11.3.0'",
            name="candidate_not_frozen",
        ),
        CheckConstraint("commit ~ '^[0-9a-f]{40}$'", name="commit_is_hash"),
        CheckConstraint(
            "char_length(migration_version) BETWEEN 1 AND 32 AND strpos(migration_version, '://') = 0",
            name="migration_is_bound",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_candidates_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    commit: Mapped[str] = mapped_column(Text)
    migration_version: Mapped[str] = mapped_column(Text)
    dependency_pin: Mapped[str] = mapped_column(Text)
    lockfile_present: Mapped[bool] = mapped_column(Boolean)
    worktree_clean: Mapped[bool] = mapped_column(Boolean)
    frozen: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformData(ResearchTables):
    """One failed data reading. The measured hole stays visible."""

    __tablename__ = "platform_data"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="data_fails"),
        CheckConstraint("gap_blocks > 0 AND gap_after_block > 0", name="gap_remains"),
        CheckConstraint(
            "genesis_checked = false AND data_certifications = 0 AND feature_rows = 0 AND spec_494_blocks = 0",
            name="data_not_certified",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_data_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    genesis_checked: Mapped[bool] = mapped_column(Boolean)
    data_certifications: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    spec_494_blocks: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformResearch(ResearchTables):
    """One unevaluated research reading. Stored runs are not acceptance."""

    __tablename__ = "platform_research"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="research_not_evaluated"),
        CheckConstraint(
            "signal_rows = 1536 AND unvalidated_signals = 1536 AND validated_strategies = 0 "
            "AND run_rows = 2 AND regime_rows = 0 AND correlation_rows = 0 AND score_rows = 0 AND feature_rows = 0",
            name="research_counts",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_research_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    signal_rows: Mapped[int] = mapped_column(Integer)
    unvalidated_signals: Mapped[int] = mapped_column(Integer)
    validated_strategies: Mapped[int] = mapped_column(Integer)
    run_rows: Mapped[int] = mapped_column(Integer)
    regime_rows: Mapped[int] = mapped_column(Integer)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    score_rows: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformRisk(ResearchTables):
    """One failed risk reading. Opening an account does not consult a research approval."""

    __tablename__ = "platform_risk"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="risk_fails"),
        CheckConstraint(
            "risk_policies = 0 AND risk_decisions = 0 AND approvals = 0 AND paper_accounts = 0 "
            "AND execution_orders = 0 AND approval_checked = false",
            name="account_path_open",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_risk_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_policies: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    approvals: Mapped[int] = mapped_column(Integer)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    execution_orders: Mapped[int] = mapped_column(Integer)
    approval_checked: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformGovernance(ResearchTables):
    """One refused governance reading. No agent contract and no approval are stored."""

    __tablename__ = "platform_governance"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="governance_refused"),
        CheckConstraint(
            "agent_contracts = 0 AND self_certified = false AND approvals = 0",
            name="agents_refused",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_governance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    agent_contracts: Mapped[int] = mapped_column(Integer)
    self_certified: Mapped[bool] = mapped_column(Boolean)
    approvals: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformIntegration(ResearchTables):
    """One unrun integration reading. No replay was executed."""

    __tablename__ = "platform_integration"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="integration_not_run"),
        CheckConstraint("replay_run = false AND integration_assurance_rows = 0", name="replay_not_run"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_integration_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    replay_run: Mapped[bool] = mapped_column(Boolean)
    integration_assurance_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformReliability(ResearchTables):
    """One unevaluated reliability reading. Recovery objectives stay empty."""

    __tablename__ = "platform_reliability"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="reliability_not_evaluated"),
        CheckConstraint(
            "incident_rows = 0 AND backup_rows = 0 AND job_id = 109 AND job_status = 'paused' "
            "AND job_cursor = '9544050' AND rpo IS NULL AND rto IS NULL",
            name="recovery_unmeasured",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_reliability_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    incident_rows: Mapped[int] = mapped_column(Integer)
    backup_rows: Mapped[int] = mapped_column(Integer)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_status: Mapped[str] = mapped_column(Text)
    job_cursor: Mapped[str] = mapped_column(Text)
    rpo: Mapped[int | None] = mapped_column(Integer)
    rto: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformSecurity(ResearchTables):
    """One failed security reading. A clear scan is not a security certificate."""

    __tablename__ = "platform_security"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="security_fails"),
        CheckConstraint(
            "gap_blocks > 0 AND approval_checked = false AND scan_clear = true",
            name="scan_is_not_a_certificate",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_security_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    approval_checked: Mapped[bool] = mapped_column(Boolean)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformDefect(ResearchTables):
    """One unauthorized remediation. The blockers stay open."""

    __tablename__ = "platform_defects"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="defects_not_authorized"),
        CheckConstraint(
            "fixes_verified = false AND reviewer_count = 0 AND blockers_open = true",
            name="blockers_stay_open",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_defects_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    fixes_verified: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    blockers_open: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformEvidence(ResearchTables):
    """One unverified evidence reading. No package is exported."""

    __tablename__ = "platform_evidence"
    __table_args__ = (
        CheckConstraint("state = 'unverified'", name="evidence_unverified"),
        CheckConstraint("package_exported = false AND reviewer_count = 0", name="package_absent"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_evidence_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    package_exported: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformHandover(ResearchTables):
    """One unrun handover. No rehearsal was executed."""

    __tablename__ = "platform_handover"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="handover_not_run"),
        CheckConstraint("rehearsed = false", name="handover_not_rehearsed"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_handover_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    rehearsed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class PlatformDecision(ResearchTables):
    """One release decision. This version stores REJECTED or DEFERRED and does not accept the candidate."""

    __tablename__ = "platform_decisions"
    __table_args__ = (
        CheckConstraint("state IN ('REJECTED', 'DEFERRED')", name="decision_known"),
        CheckConstraint(
            "certified = false AND authorizes_live = false AND reviewer_count = 0 AND scope = 'research database'",
            name="decision_does_not_accept",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_platform_decisions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureReconciliation(ResearchTables):
    """One failed reconciliation. No committed release decision is stored."""

    __tablename__ = "closure_reconciliation"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="reconciliation_fails"),
        CheckConstraint("decision_rows = 0 AND requirement_rows = 0", name="no_committed_decision"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_reconciliation_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    decision_rows: Mapped[int] = mapped_column(Integer)
    requirement_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureArchitecture(ResearchTables):
    """One unevaluated architecture reading. A document is not a closure approval."""

    __tablename__ = "closure_architecture"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="architecture_not_evaluated"),
        CheckConstraint(
            "documents_present = true AND documents_are_acceptance = false",
            name="documents_are_not_acceptance",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_architecture_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    documents_present: Mapped[bool] = mapped_column(Boolean)
    documents_are_acceptance: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureResearch(ResearchTables):
    """One unevaluated research handover. Stored runs are not acceptance."""

    __tablename__ = "closure_research"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="research_not_evaluated"),
        CheckConstraint(
            "signal_rows = 1536 AND unvalidated_signals = 1536 AND validated_strategies = 0 "
            "AND run_rows = 2 AND regime_rows = 0 AND correlation_rows = 0 AND score_rows = 0 AND feature_rows = 0",
            name="research_counts",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_research_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    signal_rows: Mapped[int] = mapped_column(Integer)
    unvalidated_signals: Mapped[int] = mapped_column(Integer)
    validated_strategies: Mapped[int] = mapped_column(Integer)
    run_rows: Mapped[int] = mapped_column(Integer)
    regime_rows: Mapped[int] = mapped_column(Integer)
    correlation_rows: Mapped[int] = mapped_column(Integer)
    score_rows: Mapped[int] = mapped_column(Integer)
    feature_rows: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureRisk(ResearchTables):
    """One failed risk handover. Opening an account does not consult a research approval."""

    __tablename__ = "closure_risk"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="risk_fails"),
        CheckConstraint(
            "risk_policies = 0 AND risk_decisions = 0 AND approvals = 0 AND paper_accounts = 0 "
            "AND execution_orders = 0 AND approval_checked = false",
            name="account_path_open",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_risk_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    risk_policies: Mapped[int] = mapped_column(Integer)
    risk_decisions: Mapped[int] = mapped_column(Integer)
    approvals: Mapped[int] = mapped_column(Integer)
    paper_accounts: Mapped[int] = mapped_column(Integer)
    execution_orders: Mapped[int] = mapped_column(Integer)
    approval_checked: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureGovernance(ResearchTables):
    """One refused governance handover. No agent contract and no approval are stored."""

    __tablename__ = "closure_governance"
    __table_args__ = (
        CheckConstraint("state = 'refused'", name="governance_refused"),
        CheckConstraint(
            "agent_contracts = 0 AND self_certified = false AND approvals = 0",
            name="agents_refused",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_governance_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    agent_contracts: Mapped[int] = mapped_column(Integer)
    self_certified: Mapped[bool] = mapped_column(Boolean)
    approvals: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureSecurity(ResearchTables):
    """One failed security handover. A clear scan is not a security certificate."""

    __tablename__ = "closure_security"
    __table_args__ = (
        CheckConstraint("state = 'FAIL'", name="security_fails"),
        CheckConstraint(
            "gap_blocks > 0 AND approval_checked = false AND scan_clear = true",
            name="scan_is_not_a_certificate",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_security_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    gap_after_block: Mapped[int] = mapped_column(BigInteger)
    gap_blocks: Mapped[int] = mapped_column(BigInteger)
    approval_checked: Mapped[bool] = mapped_column(Boolean)
    scan_clear: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureReliability(ResearchTables):
    """One unevaluated reliability handover. Recovery objectives stay empty."""

    __tablename__ = "closure_reliability"
    __table_args__ = (
        CheckConstraint("state = 'NOT_EVALUATED'", name="reliability_not_evaluated"),
        CheckConstraint(
            "incident_rows = 0 AND backup_rows = 0 AND runbook_rows = 0 AND job_id = 109 "
            "AND job_status = 'paused' AND job_cursor = '9544050' AND rpo IS NULL AND rto IS NULL",
            name="recovery_unmeasured",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_reliability_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    incident_rows: Mapped[int] = mapped_column(Integer)
    backup_rows: Mapped[int] = mapped_column(Integer)
    runbook_rows: Mapped[int] = mapped_column(Integer)
    job_id: Mapped[int] = mapped_column(BigInteger)
    job_status: Mapped[str] = mapped_column(Text)
    job_cursor: Mapped[str] = mapped_column(Text)
    rpo: Mapped[int | None] = mapped_column(Integer)
    rto: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureRelease(ResearchTables):
    """One unauthorized release reading. A clean commit without a lockfile is not frozen."""

    __tablename__ = "closure_release"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="release_not_authorized"),
        CheckConstraint(
            "frozen = false AND lockfile_present = false AND dependency_pin = 'bittensor==11.3.0' "
            "AND package_version = '0.1.0'",
            name="release_not_frozen",
        ),
        CheckConstraint("commit ~ '^[0-9a-f]{40}$'", name="commit_is_hash"),
        CheckConstraint(
            "char_length(migration_version) BETWEEN 1 AND 32 AND strpos(migration_version, '://') = 0",
            name="migration_is_bound",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_release_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    commit: Mapped[str] = mapped_column(Text)
    migration_version: Mapped[str] = mapped_column(Text)
    package_version: Mapped[str] = mapped_column(Text)
    dependency_pin: Mapped[str] = mapped_column(Text)
    lockfile_present: Mapped[bool] = mapped_column(Boolean)
    worktree_clean: Mapped[bool] = mapped_column(Boolean)
    frozen: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureRunbook(ResearchTables):
    """One unauthorized runbook reading. Existing documents are not an approval."""

    __tablename__ = "closure_runbooks"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="runbooks_not_authorized"),
        CheckConstraint("runbook_rows = 0 AND rehearsed = false", name="no_approved_runbook"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_runbooks_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    runbook_rows: Mapped[int] = mapped_column(Integer)
    rehearsed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureOwnership(ResearchTables):
    """One unauthorized ownership reading. No owner name is stored."""

    __tablename__ = "closure_ownership"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="ownership_not_authorized"),
        CheckConstraint("owner_count = 0", name="no_owner_assigned"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_ownership_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    owner_count: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureResidual(ResearchTables):
    """One unauthorized residual-risk reading. Execution and risk blockers stay open."""

    __tablename__ = "closure_residual"
    __table_args__ = (
        CheckConstraint("state = 'not_authorized'", name="residual_not_authorized"),
        CheckConstraint("blockers_open = true AND waived = false", name="blockers_not_waived"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_residual_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    blockers_open: Mapped[bool] = mapped_column(Boolean)
    waived: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureRehearsal(ResearchTables):
    """One unrun closure rehearsal. No drill was executed."""

    __tablename__ = "closure_rehearsal"
    __table_args__ = (
        CheckConstraint("state = 'not_run'", name="rehearsal_not_run"),
        CheckConstraint("rehearsed = false", name="rehearsal_not_executed"),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_rehearsal_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    rehearsed: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)


class ClosureDecision(ResearchTables):
    """One closure decision. This version stores REJECTED or DEFERRED and does not close the project."""

    __tablename__ = "closure_decisions"
    __table_args__ = (
        CheckConstraint("state IN ('REJECTED', 'DEFERRED')", name="decision_known"),
        CheckConstraint(
            "closes_project = false AND certified = false AND authorizes_live = false "
            "AND reviewer_count = 0 AND scope = 'research database'",
            name="decision_does_not_close",
        ),
        CheckConstraint("strpos(evidence, '://') = 0 AND strpos(evidence, 'CERTIFIED') = 0", name="evidence_clean"),
        CheckConstraint("execution_enabled = false", name="execution_disabled"),
        CheckConstraint("result_is_performance = false", name="not_a_performance_claim"),
        UniqueConstraint("rule_version", name="uq_closure_decisions_version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    rule_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    closes_project: Mapped[bool] = mapped_column(Boolean)
    certified: Mapped[bool] = mapped_column(Boolean)
    authorizes_live: Mapped[bool] = mapped_column(Boolean)
    reviewer_count: Mapped[int] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    execution_enabled: Mapped[bool] = mapped_column(Boolean)
    result_is_performance: Mapped[bool] = mapped_column(Boolean)
