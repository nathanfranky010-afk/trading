"""Record research-lifecycle readings. An empty hypothesis is not evidence. A rejected promotion opens no account."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.core.errors import ConfigError
from app.database.models import CollectionJob, DataQualityIssue, LiquidityEstimate, SubnetCorrelation
from app.database.models.btbs import (
    AdaptiveCertification,
    BacktestValidationFold,
    ConstructionCertification,
    DataCertification,
    PaperExperiment,
    PortfolioVersion,
    ResearchApproval,
    ResearchCycleAssurance,
    ResearchCycleCertification,
    ResearchCycleContract,
    ResearchCycleExecution,
    ResearchCycleExperiment,
    ResearchCycleHypothesis,
    ResearchCycleObservation,
    ResearchCyclePortfolio,
    ResearchCyclePromotion,
    ResearchCycleRetirement,
    ResearchCycleReview,
    ResearchCycleRevision,
    ResearchCycleStatistic,
    ResearchCycleStress,
    ResearchDataset,
    ResearchHypothesis,
    SimulationCertification,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btrs import RiskPolicy
from app.database.models.btss import Strategy, StrategyVersion

CONTRACT_VERSION = "m35-contract-v1"
HYPOTHESIS_VERSION = "m35-hypothesis-v1"
EXPERIMENT_VERSION = "m35-experiment-v1"
REVISION_VERSION = "m35-revision-v1"
STATISTICS_VERSION = "m35-statistics-v1"
EXECUTION_VERSION = "m35-execution-v1"
PORTFOLIO_VERSION = "m35-portfolio-v1"
REVIEW_VERSION = "m35-review-v1"
PROMOTION_VERSION = "m35-promotion-v1"
OBSERVATION_VERSION = "m35-observation-v1"
RETIREMENT_VERSION = "m35-retirement-v1"
CERTIFICATION_VERSION = "m35-certification-v1"
STRESS_VERSION = "m35-stress-v1"
ASSURANCE_VERSION = "m35-assurance-v1"
SCOPE = "research database"
JOB_ID = 109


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
        raise ConfigError("cycle")


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _evidence(text: str) -> str:
    if "://" in text or "CERTIFIED" in text:
        raise ConfigError("evidence")
    return text


def _quotes(session: Session) -> int:
    return _count(session, LiquidityEstimate)


def record_cycle_contract(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleContract:
    """Store uncontracted. No strategy identity, fingerprint, or expiry is written."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleContract).where(ResearchCycleContract.rule_version == CONTRACT_VERSION)
    )
    if existing is not None:
        return existing
    _guard(session)
    row = ResearchCycleContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        strategy_identity=None,
        fingerprint=None,
        expires_at=None,
        evidence=_evidence("scope is the research database; no strategy identity, fingerprint, or expiry is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_hypothesis(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleHypothesis:
    """Store INSUFFICIENT_EVIDENCE. No hypothesis text is invented."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleHypothesis).where(ResearchCycleHypothesis.rule_version == HYPOTHESIS_VERSION)
    )
    if existing is not None:
        return existing
    contract = record_cycle_contract(session, operator, recorded_at)
    datasets = _count(session, ResearchDataset)
    hypotheses = _count(session, ResearchHypothesis)
    data_rows = _count(session, DataCertification)
    data_certified = int(
        session.scalar(select(func.count()).select_from(DataCertification).where(DataCertification.certified.is_(True)))
        or 0
    )
    monitoring_rows = _count(session, AdaptiveCertification)
    monitoring_certified = int(
        session.scalar(
            select(func.count()).select_from(AdaptiveCertification).where(AdaptiveCertification.certified.is_(True))
        )
        or 0
    )
    simulation_rows = _count(session, SimulationCertification)
    portfolio_rows = _count(session, ConstructionCertification)
    if (
        contract.state != "uncontracted"
        or datasets != 0
        or hypotheses != 0
        or data_rows != 0
        or data_certified != 0
        or monitoring_rows != 0
        or monitoring_certified != 0
        or simulation_rows != 0
        or portfolio_rows != 0
    ):
        raise ConfigError("hypothesis")
    row = ResearchCycleHypothesis(
        rule_version=HYPOTHESIS_VERSION,
        state="INSUFFICIENT_EVIDENCE",
        dataset_rows=0,
        hypothesis_rows=0,
        data_certifications=0,
        monitoring_certifications=0,
        falsification=None,
        evidence=_evidence(
            "datasets 0; hypotheses 0; data certifications 0; monitoring certifications 0; falsification empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_experiment(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleExperiment:
    """Store not_run. The paused collection job is not resumed."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleExperiment).where(ResearchCycleExperiment.rule_version == EXPERIMENT_VERSION)
    )
    if existing is not None:
        return existing
    hypothesis = record_cycle_hypothesis(session, operator, recorded_at)
    campaigns = 0  # research_campaigns is retired; the table is not a live dependency
    experiments = _count(session, PaperExperiment)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    if (
        hypothesis.state != "INSUFFICIENT_EVIDENCE"
        or hypothesis.falsification is not None
        or campaigns != 0
        or experiments != 0
        or job is None
        or job.status != "paused"
        or not cursor
    ):
        raise ConfigError("experiment")
    row = ResearchCycleExperiment(
        rule_version=EXPERIMENT_VERSION,
        state="not_run",
        campaign_rows=0,
        paper_experiments=0,
        seed=None,
        evidence=_evidence(
            f"campaigns 0; paper experiments 0; seed empty; job {JOB_ID} stays paused"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    if again is None or again.status != "paused" or str(again.cursor) != cursor:
        raise ConfigError("experiment")
    return row


def record_cycle_revision(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleRevision:
    """Store NOT_EVALUATED. A code hash of 0 is counted and is not rewritten."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleRevision).where(ResearchCycleRevision.rule_version == REVISION_VERSION)
    )
    if existing is not None:
        return existing
    experiment = record_cycle_experiment(session, operator, recorded_at)
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash)))
    nonzero = sum(1 for code_hash in hashes if code_hash != "0")
    if experiment.state != "not_run" or not hashes or nonzero != 0:
        raise ConfigError("revision")
    row = ResearchCycleRevision(
        rule_version=REVISION_VERSION,
        state="NOT_EVALUATED",
        version_rows=len(hashes),
        nonzero_code_hashes=0,
        parent_lineage=None,
        evidence=_evidence(
            f"version rows {len(hashes)}; nonzero code hashes 0; parent lineage empty; no version was rewritten"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_statistics(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleStatistic:
    """Store NOT_EVALUATED. The holdout is not searched and cross_subnet stays false."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleStatistic).where(ResearchCycleStatistic.rule_version == STATISTICS_VERSION)
    )
    if existing is not None:
        return existing
    revision = record_cycle_revision(session, operator, recorded_at)
    folds = _count(session, BacktestValidationFold)
    if revision.state != "NOT_EVALUATED" or revision.parent_lineage is not None or folds != 0:
        raise ConfigError("statistics")
    row = ResearchCycleStatistic(
        rule_version=STATISTICS_VERSION,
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


def record_cycle_execution(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleExecution:
    """Store FAIL. Stored impacts are counted and a zero is not a robustness result."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleExecution).where(ResearchCycleExecution.rule_version == EXECUTION_VERSION)
    )
    if existing is not None:
        return existing
    statistics = record_cycle_statistics(session, operator, recorded_at)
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
        statistics.state != "NOT_EVALUATED"
        or statistics.holdout_searched
        or statistics.cross_subnet
        or quotes <= 0
        or zeros + nulls + nonzero != quotes
        or zeros <= 0
        or nulls <= 0
        or nonzero != 0
        or issues <= 0
    ):
        raise ConfigError("execution")
    row = ResearchCycleExecution(
        rule_version=EXECUTION_VERSION,
        state="FAIL",
        quote_rows=quotes,
        zero_impacts=zeros,
        null_impacts=nulls,
        nonzero_impacts=0,
        fee_identity_issues=issues,
        evidence=_evidence(
            f"quote rows {quotes}; zero impacts {zeros}; null impacts {nulls}; nonzero impacts 0; "
            f"fee identity issues {issues}; a stored zero is not a robustness result"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_portfolio(session: Session, operator: str, recorded_at: datetime) -> ResearchCyclePortfolio:
    """Store not_authorized. No book, correlation, or risk policy is applied."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCyclePortfolio).where(ResearchCyclePortfolio.rule_version == PORTFOLIO_VERSION)
    )
    if existing is not None:
        return existing
    execution = record_cycle_execution(session, operator, recorded_at)
    books = _count(session, PortfolioVersion)
    correlations = _count(session, SubnetCorrelation)
    policies = _count(session, RiskPolicy)
    if execution.state != "FAIL" or execution.nonzero_impacts != 0 or books != 0 or correlations != 0 or policies != 0:
        raise ConfigError("portfolio")
    row = ResearchCyclePortfolio(
        rule_version=PORTFOLIO_VERSION,
        state="not_authorized",
        portfolio_books=0,
        correlation_rows=0,
        risk_policies=0,
        evidence=_evidence("portfolio books 0; correlation rows 0; risk policies 0; risk evaluation was not called"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_review(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleReview:
    """Store not_authorized. No agent contract is inserted and none certifies itself."""
    name = _operator(operator)
    existing = session.scalar(select(ResearchCycleReview).where(ResearchCycleReview.rule_version == REVIEW_VERSION))
    if existing is not None:
        return existing
    portfolio = record_cycle_portfolio(session, operator, recorded_at)
    contracts = 0  # agent_contracts is retired; the table is not a live dependency
    if portfolio.state != "not_authorized" or contracts != 0:
        raise ConfigError("review")
    row = ResearchCycleReview(
        rule_version=REVIEW_VERSION,
        state="not_authorized",
        reviewer_count=0,
        self_certified=False,
        agent_contracts=0,
        evidence=_evidence("reviewers 0; self certified false; agent contracts 0; no tool was granted"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_promotion(session: Session, operator: str, recorded_at: datetime) -> ResearchCyclePromotion:
    """Store REJECTED. No approval is created and no paper account is opened."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCyclePromotion).where(ResearchCyclePromotion.rule_version == PROMOTION_VERSION)
    )
    if existing is not None:
        return existing
    review = record_cycle_review(session, operator, recorded_at)
    approvals = _count(session, ResearchApproval)
    accounts = _count(session, PaperAccount)
    governance = session.scalar(select(func.to_regclass(literal("btbs.governance_versions"))))
    if review.state != "not_authorized" or review.self_certified or approvals != 0 or accounts != 0 or governance is not None:
        raise ConfigError("promotion")
    row = ResearchCyclePromotion(
        rule_version=PROMOTION_VERSION,
        state="REJECTED",
        approvals=0,
        paper_accounts=0,
        governance_present=False,
        evidence=_evidence("approvals 0; paper accounts 0; governance absent; no account was opened"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_observation(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleObservation:
    """Store NOT_EVALUATED. The empty journal does not approve a strategy."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleObservation).where(ResearchCycleObservation.rule_version == OBSERVATION_VERSION)
    )
    if existing is not None:
        return existing
    promotion = record_cycle_promotion(session, operator, recorded_at)
    entries = _count(session, PaperEntry)
    if promotion.state != "REJECTED" or promotion.paper_accounts != 0 or entries != 0:
        raise ConfigError("observation")
    row = ResearchCycleObservation(
        rule_version=OBSERVATION_VERSION,
        state="NOT_EVALUATED",
        paper_entries=0,
        confirmed_cause=None,
        evidence=_evidence("paper entries 0; confirmed cause empty; feedback does not approve a strategy"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_retirement(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleRetirement:
    """Store not_authorized. Strategies stay RESEARCH and reactivation is not called."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleRetirement).where(ResearchCycleRetirement.rule_version == RETIREMENT_VERSION)
    )
    if existing is not None:
        return existing
    observation = record_cycle_observation(session, operator, recorded_at)
    statuses = tuple(session.scalars(select(Strategy.status).distinct()))
    research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    if (
        observation.state != "NOT_EVALUATED"
        or observation.confirmed_cause is not None
        or statuses != ("RESEARCH",)
        or research <= 0
        or validated != 0
    ):
        raise ConfigError("retirement")
    row = ResearchCycleRetirement(
        rule_version=RETIREMENT_VERSION,
        state="not_authorized",
        retired=False,
        reinstated=False,
        research_strategies=research,
        evidence=_evidence(
            f"research strategies {research}; retired false; reinstated false; no strategy was suspended"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_certificate(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleCertification:
    """Store not_authorized. Insufficient evidence and a rejected promotion are not a lifecycle certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleCertification).where(ResearchCycleCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    retirement = record_cycle_retirement(session, operator, recorded_at)
    hypothesis = session.scalar(
        select(ResearchCycleHypothesis).where(ResearchCycleHypothesis.rule_version == HYPOTHESIS_VERSION)
    )
    execution = session.scalar(
        select(ResearchCycleExecution).where(ResearchCycleExecution.rule_version == EXECUTION_VERSION)
    )
    promotion = session.scalar(
        select(ResearchCyclePromotion).where(ResearchCyclePromotion.rule_version == PROMOTION_VERSION)
    )
    if (
        retirement.state != "not_authorized"
        or retirement.retired
        or retirement.reinstated
        or hypothesis is None
        or execution is None
        or promotion is None
        or hypothesis.state != "INSUFFICIENT_EVIDENCE"
        or execution.state != "FAIL"
        or promotion.state != "REJECTED"
        or promotion.governance_present
    ):
        raise ConfigError("certification")
    row = ResearchCycleCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "hypothesis is INSUFFICIENT_EVIDENCE; execution is FAIL; promotion is REJECTED; reviewers 0; "
            "certified false; this reading does not certify a lifecycle"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cycle_stress(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleStress:
    """Store not_run. A clear signing scan does not grant a tool or change a strategy."""
    name = _operator(operator)
    existing = session.scalar(select(ResearchCycleStress).where(ResearchCycleStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    certification = record_cycle_certificate(session, operator, recorded_at)
    before_quotes = _quotes(session)
    before_research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    before_contracts = 0  # agent_contracts is retired; the table is not a live dependency
    offenders = signing_offenders()
    if (
        certification.state != "not_authorized"
        or certification.certified
        or before_quotes <= 0
        or before_research <= 0
        or before_contracts != 0
        or offenders
    ):
        raise ConfigError("stress")
    row = ResearchCycleStress(
        rule_version=STRESS_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        rows_changed=0,
        evidence=_evidence("signing scan clear; no strategy was changed; a clear scan is not an agent safety test"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if (
        _quotes(session) != before_quotes
        or 0 != before_contracts
        or int(session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0)
        != before_research
    ):
        raise ConfigError("stress")
    return row


def record_cycle_assurance(session: Session, operator: str, recorded_at: datetime) -> ResearchCycleAssurance:
    """Store not_authorized. The lifecycle is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(
        select(ResearchCycleAssurance).where(ResearchCycleAssurance.rule_version == ASSURANCE_VERSION)
    )
    if existing is not None:
        return existing
    stress = record_cycle_stress(session, operator, recorded_at)
    if stress.state != "not_run" or stress.injection_run or stress.rows_changed != 0:
        raise ConfigError("assurance")
    row = ResearchCycleAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        activates_strategy=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify a lifecycle "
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
