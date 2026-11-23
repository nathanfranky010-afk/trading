"""Record portfolio-construction readings. An empty book is not an allocation. A zero impact is not a cost."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.core.errors import ConfigError
from app.database.models import DataQualityIssue, LiquidityEstimate, MarketRegime, SubnetCorrelation, TradingFeature
from app.database.models.btbs import (
    BacktestValidationFold,
    ConstructionAssurance,
    ConstructionBudget,
    ConstructionCertification,
    ConstructionConcentration,
    ConstructionContract,
    ConstructionDependency,
    ConstructionEligibility,
    ConstructionLiquidity,
    ConstructionRegime,
    ConstructionStability,
    ConstructionStress,
    ConstructionTail,
    ConstructionTurnover,
    DataCertification,
    PortfolioVersion,
    ResearchDataset,
    SimulationCertification,
    StrategyCandidate,
)
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy, StrategySignal

CONTRACT_VERSION = "m33-contract-v1"
ELIGIBILITY_VERSION = "m33-eligibility-v1"
DEPENDENCY_VERSION = "m33-dependency-v1"
BUDGET_VERSION = "m33-budget-v1"
LIQUIDITY_VERSION = "m33-liquidity-v1"
CONCENTRATION_VERSION = "m33-concentration-v1"
TURNOVER_VERSION = "m33-turnover-v1"
REGIME_VERSION = "m33-regime-v1"
TAIL_VERSION = "m33-tail-v1"
STABILITY_VERSION = "m33-stability-v1"
CERTIFICATION_VERSION = "m33-certification-v1"
STRESS_VERSION = "m33-stress-v1"
ASSURANCE_VERSION = "m33-assurance-v1"
SCOPE = "research database"


def _operator(operator: str) -> str:
    if not operator.strip():
        raise ConfigError("operator")
    return operator.strip()


def _guard(session: Session) -> None:
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    if accounts != 0 or validated != 0:
        raise ConfigError("construction")


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _evidence(text: str) -> str:
    if "://" in text or "CERTIFIED" in text:
        raise ConfigError("evidence")
    return text


def _quotes(session: Session) -> int:
    return _count(session, LiquidityEstimate)


def record_construction_contract(session: Session, operator: str, recorded_at: datetime) -> ConstructionContract:
    """Store uncontracted. No identity, fingerprint, budget, or lambda is written."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionContract).where(ConstructionContract.rule_version == CONTRACT_VERSION)
    )
    if existing is not None:
        return existing
    _guard(session)
    row = ConstructionContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        portfolio_identity=None,
        fingerprint=None,
        capital_budget_rao=None,
        risk_aversion=None,
        evidence=_evidence(
            "scope is the research database; no portfolio identity, fingerprint, budget, or lambda is stored"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_candidate_eligibility(session: Session, operator: str, recorded_at: datetime) -> ConstructionEligibility:
    """Store ineligible. Research strategies are counted and none is activated."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionEligibility).where(ConstructionEligibility.rule_version == ELIGIBILITY_VERSION)
    )
    if existing is not None:
        return existing
    contract = record_construction_contract(session, operator, recorded_at)
    statuses = tuple(session.scalars(select(Strategy.status).distinct()))
    research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    signals = _count(session, StrategySignal)
    unvalidated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "UNVALIDATED")
        )
        or 0
    )
    datasets = _count(session, ResearchDataset)
    candidates = _count(session, StrategyCandidate)
    data_certified = int(
        session.scalar(select(func.count()).select_from(DataCertification).where(DataCertification.certified.is_(True)))
        or 0
    )
    data_rows = _count(session, DataCertification)
    simulation_certified = int(
        session.scalar(
            select(func.count()).select_from(SimulationCertification).where(SimulationCertification.certified.is_(True))
        )
        or 0
    )
    simulation_rows = _count(session, SimulationCertification)
    if (
        contract.state != "uncontracted"
        or statuses != ("RESEARCH",)
        or research <= 0
        or validated != 0
        or signals <= 0
        or unvalidated != signals
        or datasets != 0
        or candidates != 0
        or data_certified != 0
        or data_rows != 0
        or simulation_certified != 0
        or simulation_rows != 0
    ):
        raise ConfigError("eligibility")
    row = ConstructionEligibility(
        rule_version=ELIGIBILITY_VERSION,
        state="ineligible",
        research_strategies=research,
        validated_strategies=0,
        signal_rows=signals,
        unvalidated_signals=unvalidated,
        dataset_rows=0,
        candidate_rows=0,
        data_certifications=0,
        simulation_certifications=0,
        evidence=_evidence(
            f"research strategies {research}; validated strategies 0; unvalidated signals {signals}; "
            "datasets 0; candidates 0; data certifications 0; simulation certifications 0; no strategy was activated"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_dependency_reading(session: Session, operator: str, recorded_at: datetime) -> ConstructionDependency:
    """Store NOT_EVALUATED. No return is aligned and no covariance is estimated."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionDependency).where(ConstructionDependency.rule_version == DEPENDENCY_VERSION)
    )
    if existing is not None:
        return existing
    eligibility = record_candidate_eligibility(session, operator, recorded_at)
    correlations = _count(session, SubnetCorrelation)
    features = _count(session, TradingFeature)
    if eligibility.state != "ineligible" or correlations != 0 or features != 0:
        raise ConfigError("dependency")
    row = ConstructionDependency(
        rule_version=DEPENDENCY_VERSION,
        state="NOT_EVALUATED",
        correlation_rows=0,
        feature_rows=0,
        shrinkage=None,
        condition_number=None,
        evidence=_evidence("correlation rows 0; feature rows 0; shrinkage empty; condition number empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_capital_budget(session: Session, operator: str, recorded_at: datetime) -> ConstructionBudget:
    """Store infeasible. No capital amount, weight, or lambda is written."""
    name = _operator(operator)
    existing = session.scalar(select(ConstructionBudget).where(ConstructionBudget.rule_version == BUDGET_VERSION))
    if existing is not None:
        return existing
    dependency = record_dependency_reading(session, operator, recorded_at)
    books = _count(session, PortfolioVersion)
    policies = _count(session, RiskPolicy)
    if dependency.state != "NOT_EVALUATED" or dependency.shrinkage is not None or books != 0 or policies != 0:
        raise ConfigError("budget")
    row = ConstructionBudget(
        rule_version=BUDGET_VERSION,
        state="infeasible",
        portfolio_books=0,
        risk_policies=0,
        risk_aversion=None,
        evidence=_evidence("portfolio books 0; risk policies 0; lambda empty; no solver was called"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_liquidity_allocation(session: Session, operator: str, recorded_at: datetime) -> ConstructionLiquidity:
    """Store FAIL. Stored impacts are counted and a zero is not used as a cost."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionLiquidity).where(ConstructionLiquidity.rule_version == LIQUIDITY_VERSION)
    )
    if existing is not None:
        return existing
    budget = record_capital_budget(session, operator, recorded_at)
    quotes = _quotes(session)
    zeros = int(
        session.scalar(select(func.count()).select_from(LiquidityEstimate).where(LiquidityEstimate.price_impact == 0))
        or 0
    )
    nulls = int(
        session.scalar(
            select(func.count()).select_from(LiquidityEstimate).where(LiquidityEstimate.price_impact.is_(None))
        )
        or 0
    )
    nonzero = int(
        session.scalar(
            select(func.count())
            .select_from(LiquidityEstimate)
            .where(LiquidityEstimate.price_impact.is_not(None), LiquidityEstimate.price_impact != 0)
        )
        or 0
    )
    issues = int(
        session.scalar(
            select(func.count())
            .select_from(DataQualityIssue)
            .where(DataQualityIssue.issue_code == "fee_identity", DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    if (
        budget.state != "infeasible"
        or quotes <= 0
        or zeros + nulls + nonzero != quotes
        or zeros <= 0
        or nulls <= 0
        or nonzero != 0
        or issues <= 0
    ):
        raise ConfigError("liquidity")
    row = ConstructionLiquidity(
        rule_version=LIQUIDITY_VERSION,
        state="FAIL",
        quote_rows=quotes,
        zero_impacts=zeros,
        null_impacts=nulls,
        nonzero_impacts=0,
        fee_identity_issues=issues,
        evidence=_evidence(
            f"quote rows {quotes}; zero impacts {zeros}; null impacts {nulls}; nonzero impacts 0; "
            f"fee identity issues {issues}; a stored zero is not a portfolio cost"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_concentration_control(session: Session, operator: str, recorded_at: datetime) -> ConstructionConcentration:
    """Store not_authorized. Risk evaluation is not called."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionConcentration).where(ConstructionConcentration.rule_version == CONCENTRATION_VERSION)
    )
    if existing is not None:
        return existing
    liquidity = record_liquidity_allocation(session, operator, recorded_at)
    policies = _count(session, RiskPolicy)
    decisions = _count(session, RiskDecision)
    if liquidity.state != "FAIL" or liquidity.nonzero_impacts != 0 or policies != 0 or decisions != 0:
        raise ConfigError("concentration")
    row = ConstructionConcentration(
        rule_version=CONCENTRATION_VERSION,
        state="not_authorized",
        risk_policies=0,
        risk_decisions=0,
        evidence=_evidence("risk policies 0; risk decisions 0; this reading does not override risk"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_turnover_reading(session: Session, operator: str, recorded_at: datetime) -> ConstructionTurnover:
    """Store not_authorized. No account is opened and no rebalance is run."""
    name = _operator(operator)
    existing = session.scalar(select(ConstructionTurnover).where(ConstructionTurnover.rule_version == TURNOVER_VERSION))
    if existing is not None:
        return existing
    concentration = record_concentration_control(session, operator, recorded_at)
    accounts = _count(session, PaperAccount)
    books = _count(session, PortfolioVersion)
    if concentration.state != "not_authorized" or accounts != 0 or books != 0:
        raise ConfigError("turnover")
    row = ConstructionTurnover(
        rule_version=TURNOVER_VERSION,
        state="not_authorized",
        paper_accounts=0,
        portfolio_books=0,
        turnover=None,
        evidence=_evidence("paper accounts 0; portfolio books 0; turnover empty; no account was opened"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_regime_allocation(session: Session, operator: str, recorded_at: datetime) -> ConstructionRegime:
    """Store NOT_EVALUATED. No regime label is written."""
    name = _operator(operator)
    existing = session.scalar(select(ConstructionRegime).where(ConstructionRegime.rule_version == REGIME_VERSION))
    if existing is not None:
        return existing
    turnover = record_turnover_reading(session, operator, recorded_at)
    regimes = _count(session, MarketRegime)
    if turnover.state != "not_authorized" or turnover.turnover is not None or regimes != 0:
        raise ConfigError("regime")
    row = ConstructionRegime(
        rule_version=REGIME_VERSION,
        state="NOT_EVALUATED",
        regime_rows=0,
        evidence=_evidence("regime rows 0; no label was written"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_tail_reading(session: Session, operator: str, recorded_at: datetime) -> ConstructionTail:
    """Store NOT_EVALUATED. No tail loss is invented."""
    name = _operator(operator)
    existing = session.scalar(select(ConstructionTail).where(ConstructionTail.rule_version == TAIL_VERSION))
    if existing is not None:
        return existing
    regime = record_regime_allocation(session, operator, recorded_at)
    if regime.state != "NOT_EVALUATED" or regime.regime_rows != 0:
        raise ConfigError("tail")
    row = ConstructionTail(
        rule_version=TAIL_VERSION,
        state="NOT_EVALUATED",
        tail_loss_rao=None,
        scenario_rows=0,
        evidence=_evidence("tail loss empty; scenario rows 0; no shock was invented"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_stability_reading(session: Session, operator: str, recorded_at: datetime) -> ConstructionStability:
    """Store NOT_EVALUATED. The holdout is not searched and cross_subnet stays false."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionStability).where(ConstructionStability.rule_version == STABILITY_VERSION)
    )
    if existing is not None:
        return existing
    tail = record_tail_reading(session, operator, recorded_at)
    folds = _count(session, BacktestValidationFold)
    if tail.state != "NOT_EVALUATED" or tail.tail_loss_rao is not None or folds != 0:
        raise ConfigError("stability")
    row = ConstructionStability(
        rule_version=STABILITY_VERSION,
        state="NOT_EVALUATED",
        validation_folds=0,
        holdout_searched=False,
        cross_subnet=False,
        evidence=_evidence("validation folds 0; holdout not searched; cross_subnet false"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_portfolio_certificate(session: Session, operator: str, recorded_at: datetime) -> ConstructionCertification:
    """Store not_authorized. Ineligible strategies and a failed liquidity reading are not a portfolio certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionCertification).where(ConstructionCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    stability = record_stability_reading(session, operator, recorded_at)
    eligibility = session.scalar(
        select(ConstructionEligibility).where(ConstructionEligibility.rule_version == ELIGIBILITY_VERSION)
    )
    dependency = session.scalar(
        select(ConstructionDependency).where(ConstructionDependency.rule_version == DEPENDENCY_VERSION)
    )
    liquidity = session.scalar(
        select(ConstructionLiquidity).where(ConstructionLiquidity.rule_version == LIQUIDITY_VERSION)
    )
    if (
        stability.state != "NOT_EVALUATED"
        or stability.holdout_searched
        or stability.cross_subnet
        or eligibility is None
        or dependency is None
        or liquidity is None
        or eligibility.state != "ineligible"
        or eligibility.validated_strategies != 0
        or dependency.state != "NOT_EVALUATED"
        or liquidity.state != "FAIL"
        or liquidity.nonzero_impacts != 0
    ):
        raise ConfigError("certification")
    row = ConstructionCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "eligibility is ineligible; dependency is NOT_EVALUATED; liquidity is FAIL; reviewers 0; "
            "certified false; this reading does not certify a portfolio"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_allocation_stress(session: Session, operator: str, recorded_at: datetime) -> ConstructionStress:
    """Store not_run. A clear signing scan does not change a quote or a strategy."""
    name = _operator(operator)
    existing = session.scalar(select(ConstructionStress).where(ConstructionStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    certification = record_portfolio_certificate(session, operator, recorded_at)
    before = _quotes(session)
    research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    offenders = signing_offenders()
    if certification.state != "not_authorized" or certification.certified or before <= 0 or research <= 0 or offenders:
        raise ConfigError("stress")
    row = ConstructionStress(
        rule_version=STRESS_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        rows_changed=0,
        evidence=_evidence(
            "signing scan clear; no quote was changed; a clear scan is not a portfolio stress test"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after_quotes = _quotes(session)
    after_research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    if after_quotes != before or after_research != research:
        raise ConfigError("stress")
    return row


def record_allocation_assurance(session: Session, operator: str, recorded_at: datetime) -> ConstructionAssurance:
    """Store not_authorized. The portfolio is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(
        select(ConstructionAssurance).where(ConstructionAssurance.rule_version == ASSURANCE_VERSION)
    )
    if existing is not None:
        return existing
    stress = record_allocation_stress(session, operator, recorded_at)
    if stress.state != "not_run" or stress.injection_run or stress.rows_changed != 0:
        raise ConfigError("assurance")
    row = ConstructionAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        activates_portfolio=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify a portfolio "
            "and does not authorize live trading"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
