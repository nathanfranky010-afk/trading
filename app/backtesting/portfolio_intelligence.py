"""Record a portfolio dataset request. A gapped window is rejected and no return is filled."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES, _closed_buckets, _short
from app.backtesting.dataset import Request, build
from app.backtesting.lifecycle import reactivate
from app.backtesting.metrics import measure
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.config.settings import RegimeSettings
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, LiquidityEstimate, SubnetPoolSnapshot
from app.database.models.btas import SubnetCorrelation
from app.database.models.btbs import (
    CapitalEfficiency,
    PortfolioCovariance,
    PortfolioDataset,
    PortfolioExperiment,
    PortfolioLiquidity,
    PortfolioOptimization,
    PortfolioPolicyRequest,
    PortfolioRebalance,
    PortfolioRiskBudget,
    PortfolioStress,
    PortfolioValidation,
    PortfolioVersion,
    PortfolioWeight,
    RebalanceDecision,
    BacktestValidationFold,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btes import ExecutionOrder
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy

RULE_VERSION = "m18-dataset-v1"
COVARIANCE_VERSION = "m18-covariance-v1"
EFFICIENCY_VERSION = "m18-efficiency-v1"
OPTIMIZATION_VERSION = "m18-optimization-v1"
LIQUIDITY_VERSION = "m18-liquidity-v1"
RISK_VERSION = "m18-risk-v1"
REBALANCE_VERSION = "m18-rebalance-v1"
STRESS_VERSION = "m18-stress-v1"
VALIDATION_VERSION = "m18-validation-v1"
EXPERIMENT_VERSION = "m18-experiment-v1"
POLICY_VERSION = "m18-policy-v1"
METHODS = (
    "equal_weight",
    "risk_budget",
    "volatility_adjusted",
    "mean_variance",
    "robust_covariance",
    "liquidity_constrained",
)


def record_dataset(session: Session, operator: str, recorded_at: datetime) -> PortfolioDataset:
    """Store the rejected window from the first stored block through the analytics checkpoint."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioDataset).where(PortfolioDataset.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    start = session.scalar(select(func.min(Block.block_number)))
    candles = session.get(CollectionCheckpoint, CANDLES)
    if start is None or candles is None or candles.last_block is None:
        raise ConfigError("checkpoint")
    finish = int(candles.last_block)
    dataset = build(session, Request(int(start), finish), recorded_at)
    if dataset.status != "rejected" or dataset.rejection != "range_not_stored":
        raise ConfigError("dataset")
    stored = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.block_number.between(int(start), finish))) or 0
    )
    gap = finish - int(start) + 1 - stored
    if gap < 1:
        raise ConfigError("dataset")
    fingerprint = _fingerprint(int(start), finish, gap, dataset.rejection, dataset.checksum)
    row = PortfolioDataset(
        rule_version=RULE_VERSION,
        research_dataset_id=dataset.id,
        status="rejected",
        from_block=int(start),
        to_block=finish,
        gap_blocks=gap,
        filled_returns=0,
        return_rao=None,
        fingerprint=fingerprint,
        evidence=(
            f"from {int(start)} to {finish}; rejection {dataset.rejection}; gap of {gap} blocks; "
            f"filled returns 0; fingerprint {fingerprint}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _fingerprint(start: int, finish: int, gap: int, rejection: str, research_checksum: str) -> str:
    payload = {
        "filled_returns": 0,
        "from_block": start,
        "gap_blocks": gap,
        "rejection": rejection,
        "research_checksum": research_checksum,
        "return_rao": None,
        "rule_version": RULE_VERSION,
        "to_block": finish,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def record_covariance(session: Session, operator: str, observed_at: datetime) -> PortfolioCovariance:
    """Store an unavailable covariance. No shrinkage constant and no condition number are invented."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioCovariance).where(PortfolioCovariance.rule_version == COVARIANCE_VERSION))
    if existing is not None:
        return existing
    candles = session.get(CollectionCheckpoint, CANDLES)
    if candles is None or candles.last_block is None:
        raise ConfigError("checkpoint")
    checkpoint = int(candles.last_block)
    regime = RegimeSettings()
    required = regime.lookback_buckets + 1
    stored = len(_closed_buckets(session, "5m", checkpoint, None))
    correlations = int(
        session.scalar(
            select(func.count()).select_from(SubnetCorrelation).where(SubnetCorrelation.as_of_block <= checkpoint)
        )
        or 0
    )
    if stored >= required and correlations > 0:
        reason = "no documented portfolio covariance is stored"
    else:
        reason = _short(session, checkpoint, regime.lookback_buckets, regime.lookback)
        if correlations == 0:
            reason = f"{reason}; no correlation row is stored through the checkpoint"
    row = PortfolioCovariance(
        rule_version=COVARIANCE_VERSION,
        status="unavailable",
        correlation_rows=correlations,
        required_buckets=required,
        stored_buckets=stored,
        shrinkage=None,
        condition_number=None,
        evidence=f"{reason}; shrinkage unavailable; condition number empty",
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_efficiency(session: Session, operator: str, observed_at: datetime) -> CapitalEfficiency:
    """Store an insufficient reading. Run 82 is not a marginal contribution."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(CapitalEfficiency).where(CapitalEfficiency.rule_version == EFFICIENCY_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accounts != 0 or journal != 0:
        raise ConfigError("journal")
    report = measure(())
    if (
        report.net_pnl_tao_rao is not None
        or report.max_drawdown_tao_rao is not None
        or report.turnover is not None
        or report.fees_tao_rao is not None
    ):
        raise ConfigError("efficiency")
    row = CapitalEfficiency(
        rule_version=EFFICIENCY_VERSION,
        status="INSUFFICIENT_DATA",
        paper_accounts=accounts,
        utilization=None,
        unallocated_rao=None,
        turnover=None,
        drawdown_contribution_rao=None,
        copied_run_id=None,
        evidence=(
            f"paper accounts {accounts}; journal {journal}; utilization empty; unallocated empty; "
            "turnover empty; drawdown contribution empty; run 82 is not a marginal contribution"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_optimization(session: Session, operator: str, recorded_at: datetime) -> tuple[PortfolioOptimization, ...]:
    """Store the six methods as unavailable. No solver is called and the holdout is not scored."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = list(
        session.scalars(
            select(PortfolioOptimization)
            .where(PortfolioOptimization.rule_version == OPTIMIZATION_VERSION)
            .order_by(PortfolioOptimization.method)
        )
    )
    if existing:
        return tuple(existing)
    books = int(session.scalar(select(func.count()).select_from(PortfolioVersion)) or 0)
    evidence = f"portfolio books {books}; holdout not scored; lambda empty; no solver was called"
    rows = [
        PortfolioOptimization(
            rule_version=OPTIMIZATION_VERSION,
            method=method,
            status="unavailable",
            portfolio_books=books,
            holdout_scored=False,
            risk_aversion=None,
            evidence=evidence,
            operator=operator.strip(),
            recorded_at=recorded_at,
            execution_enabled=False,
            result_is_performance=False,
        )
        for method in METHODS
    ]
    session.add_all(rows)
    session.flush()
    return tuple(sorted(rows, key=lambda item: item.method))


def record_liquidity(session: Session, operator: str, observed_at: datetime) -> PortfolioLiquidity:
    """Store not_applied. The fee identity is checked, and a stored impact of zero is not used."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioLiquidity).where(PortfolioLiquidity.rule_version == LIQUIDITY_VERSION))
    if existing is not None:
        return existing
    checked = matched = unevaluated = zero_impacts = null_impacts = 0
    quotes = session.scalars(select(LiquidityEstimate).order_by(LiquidityEstimate.block_number, LiquidityEstimate.size_rao))
    for quote in quotes:
        if quote.price_impact is None:
            null_impacts += 1
        elif quote.price_impact == 0:
            zero_impacts += 1
        rate = session.scalar(
            select(SubnetPoolSnapshot.fee_rate).where(
                SubnetPoolSnapshot.block_number == quote.block_number,
                SubnetPoolSnapshot.lifecycle_id == quote.lifecycle_id,
            )
        )
        if quote.fee_rao is None or rate is None:
            unevaluated += 1
            continue
        checked += 1
        if int(quote.fee_rao) == (int(quote.size_rao) * int(rate)) // FEE_RATE_DENOMINATOR:
            matched += 1
    if checked != matched or checked == 0:
        raise ConfigError("fee")
    weights = int(
        session.scalar(select(func.count()).select_from(PortfolioWeight).where(PortfolioWeight.kind != "cash")) or 0
    )
    row = PortfolioLiquidity(
        rule_version=LIQUIDITY_VERSION,
        status="not_applied",
        quotes_checked=checked,
        quotes_matched=matched,
        quotes_unevaluated=unevaluated,
        zero_impacts=zero_impacts,
        null_impacts=null_impacts,
        capacity_rao=None,
        impact_measured=False,
        evidence=(
            f"checked {checked}; matched {matched}; unevaluated {unevaluated}; "
            f"stored impact 0 on {zero_impacts} quotes is not a measurement; "
            f"empty impact {null_impacts}; subnet weights {weights}; capacity empty"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_risk_budget(session: Session, operator: str, recorded_at: datetime) -> PortfolioRiskBudget:
    """Store a refused budget. This does not write an approving risk decision."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioRiskBudget).where(PortfolioRiskBudget.rule_version == RISK_VERSION))
    if existing is not None:
        return existing
    before = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    configured = int(
        session.scalar(
            select(func.count())
            .select_from(RiskPolicy)
            .where(RiskPolicy.risk_budget.is_not(None), RiskPolicy.stop_distance.is_not(None))
        )
        or 0
    )
    reason = "r and d are unset" if configured == 0 else "a stored budget is not applied"
    row = PortfolioRiskBudget(
        rule_version=RISK_VERSION,
        state="refused",
        configured_policies=configured,
        approving_decisions=before,
        risk_budget=None,
        stop_distance=None,
        evidence=(
            f"configured policies {configured}; approving decisions {before}; {reason}; "
            "no approving risk decision was written"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    if after != before:
        raise ConfigError("decision")
    return row


def record_rebalance(session: Session, operator: str, recorded_at: datetime) -> PortfolioRebalance:
    """Store an unavailable rebalance. No trade and no weight change are written."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioRebalance).where(PortfolioRebalance.rule_version == REBALANCE_VERSION))
    if existing is not None:
        return existing
    weights = int(session.scalar(select(func.count()).select_from(PortfolioWeight)) or 0)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    orders = int(session.scalar(select(func.count()).select_from(ExecutionOrder)) or 0)
    decisions = int(session.scalar(select(func.count()).select_from(RebalanceDecision)) or 0)
    row = PortfolioRebalance(
        rule_version=REBALANCE_VERSION,
        state="unavailable",
        prior_weights=weights,
        paper_accounts=accounts,
        trade_count=0,
        turnover=None,
        evidence=(
            f"prior weights {weights}; paper accounts {accounts}; "
            "turnover empty; no trade was created"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if int(session.scalar(select(func.count()).select_from(ExecutionOrder)) or 0) != orders:
        raise ConfigError("order")
    if int(session.scalar(select(func.count()).select_from(RebalanceDecision)) or 0) != decisions:
        raise ConfigError("rebalance")
    return row


def record_stress(session: Session, operator: str, observed_at: datetime) -> PortfolioStress:
    """Store not_observed. No decline is invented and no synthetic path is labeled as a chain event."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioStress).where(PortfolioStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    row = PortfolioStress(
        rule_version=STRESS_VERSION,
        state="not_observed",
        historical_scenarios=0,
        synthetic_scenarios=0,
        observed_decline_rao=None,
        synthetic_as_chain=False,
        evidence="historical scenarios 0; synthetic scenarios 0; no synthetic path is labeled as a chain event",
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_validation(session: Session, operator: str, recorded_at: datetime) -> PortfolioValidation:
    """Store not_scored. The holdout is not searched and cross_subnet stays false."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioValidation).where(PortfolioValidation.rule_version == VALIDATION_VERSION))
    if existing is not None:
        return existing
    folds = session.scalars(select(BacktestValidationFold)).all()
    pnl_rows = sum(1 for fold in folds if (fold.parameters or {}).get("test_pnl_tao_rao") is not None)
    row = PortfolioValidation(
        rule_version=VALIDATION_VERSION,
        state="not_scored",
        folds=len(folds),
        test_pnl_rows=pnl_rows,
        test_pnl_rao=None,
        cross_subnet=False,
        holdout_searched=False,
        evidence=(
            f"folds {len(folds)}; test P&L rows {pnl_rows}; holdout not searched; cross_subnet false"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_experiment(session: Session, operator: str, recorded_at: datetime) -> PortfolioExperiment:
    """Store not_opened. No paper account is created."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioExperiment).where(PortfolioExperiment.rule_version == EXPERIMENT_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accounts != 0 or journal != 0:
        raise ConfigError("account")
    row = PortfolioExperiment(
        rule_version=EXPERIMENT_VERSION,
        state="not_opened",
        paper_accounts=accounts,
        journal_entries=journal,
        paper_account_id=None,
        cash_rao=None,
        evidence=f"not_opened; paper accounts {accounts}; journal {journal}; cash empty",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0) != accounts:
        raise ConfigError("account")
    return row


def record_policy(session: Session, operator: str, requested_at: datetime) -> PortfolioPolicyRequest:
    """Store a refused promotion. Governance is absent, and no policy is activated."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioPolicyRequest).where(PortfolioPolicyRequest.rule_version == POLICY_VERSION))
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("policy")
    absence = "absent" if not present else "present"
    row = PortfolioPolicyRequest(
        rule_version=POLICY_VERSION,
        state="refused",
        governance_present=present,
        activated=False,
        evidence=f"btbs.governance_versions is {absence}; reactivate raises approval; no policy was activated",
        operator=operator.strip(),
        requested_at=requested_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    if after != before or any(status == "VALIDATED" for _, status in after):
        raise ConfigError("strategy")
    return row
