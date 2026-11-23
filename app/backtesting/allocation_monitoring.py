"""Record allocation-monitoring readings. An empty journal is not degradation. A zero impact is not cost drift."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.baseline import MIN_CLOSED_TRADES
from app.backtesting.certification import signing_offenders
from app.core.errors import ConfigError
from app.database.models import DataQualityIssue, LiquidityEstimate, MarketRegime, SubnetCorrelation, TradingFeature
from app.database.models.btbs import (
    AdaptiveAllocation,
    AdaptiveAssurance,
    AdaptiveAttribution,
    AdaptiveCertification,
    AdaptiveChange,
    AdaptiveContract,
    AdaptiveCorrelation,
    AdaptiveDegradation,
    AdaptiveLiquidity,
    AdaptiveReallocation,
    AdaptiveRestriction,
    AdaptiveSignal,
    AdaptiveStress,
    BacktestRun,
    PortfolioVersion,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy, StrategySignal

CONTRACT_VERSION = "m34-contract-v1"
DEGRADATION_VERSION = "m34-degradation-v1"
ALLOCATION_VERSION = "m34-allocation-v1"
CORRELATION_VERSION = "m34-correlation-v1"
LIQUIDITY_VERSION = "m34-liquidity-v1"
SIGNAL_VERSION = "m34-signal-v1"
ATTRIBUTION_VERSION = "m34-attribution-v1"
CHANGE_VERSION = "m34-change-v1"
RESTRICTION_VERSION = "m34-restriction-v1"
REALLOCATION_VERSION = "m34-reallocation-v1"
CERTIFICATION_VERSION = "m34-certification-v1"
STRESS_VERSION = "m34-stress-v1"
ASSURANCE_VERSION = "m34-assurance-v1"
SCOPE = "research database"
SAMPLE_FLOOR = 2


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
        raise ConfigError("adaptive")


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _evidence(text: str) -> str:
    if "://" in text or "CERTIFIED" in text:
        raise ConfigError("evidence")
    return text


def _quotes(session: Session) -> int:
    return _count(session, LiquidityEstimate)


def record_adaptive_contract(session: Session, operator: str, recorded_at: datetime) -> AdaptiveContract:
    """Store uncontracted. No baseline, window, threshold, or fingerprint is written."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveContract).where(AdaptiveContract.rule_version == CONTRACT_VERSION))
    if existing is not None:
        return existing
    _guard(session)
    row = AdaptiveContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        baseline_identity=None,
        observation_window=None,
        threshold=None,
        fingerprint=None,
        evidence=_evidence(
            "scope is the research database; no baseline, window, threshold, or fingerprint is stored"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_degradation_reading(session: Session, operator: str, recorded_at: datetime) -> AdaptiveDegradation:
    """Store INSUFFICIENT_DATA. The empty journal stays below the existing closed-trade floor."""
    name = _operator(operator)
    existing = session.scalar(
        select(AdaptiveDegradation).where(AdaptiveDegradation.rule_version == DEGRADATION_VERSION)
    )
    if existing is not None:
        return existing
    contract = record_adaptive_contract(session, operator, recorded_at)
    journal = _count(session, PaperEntry)
    if contract.state != "uncontracted" or journal != 0 or MIN_CLOSED_TRADES != SAMPLE_FLOOR:
        raise ConfigError("degradation")
    row = AdaptiveDegradation(
        rule_version=DEGRADATION_VERSION,
        state="INSUFFICIENT_DATA",
        journal_entries=0,
        closed_trades=0,
        min_closed_trades=SAMPLE_FLOOR,
        sharpe=None,
        drawdown_rao=None,
        cusum=None,
        evidence=_evidence(
            f"journal entries 0; closed trades 0; floor {SAMPLE_FLOOR}; Sharpe empty; drawdown empty; CUSUM unavailable"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_allocation_drift(session: Session, operator: str, recorded_at: datetime) -> AdaptiveAllocation:
    """Store INSUFFICIENT_DATA. No target weight and no observed weight are written."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveAllocation).where(AdaptiveAllocation.rule_version == ALLOCATION_VERSION))
    if existing is not None:
        return existing
    degradation = record_degradation_reading(session, operator, recorded_at)
    books = _count(session, PortfolioVersion)
    entries = _count(session, PaperEntry)
    if degradation.state != "INSUFFICIENT_DATA" or degradation.closed_trades != 0 or books != 0 or entries != 0:
        raise ConfigError("allocation")
    row = AdaptiveAllocation(
        rule_version=ALLOCATION_VERSION,
        state="INSUFFICIENT_DATA",
        portfolio_books=0,
        paper_entries=0,
        allocation_drift=None,
        evidence=_evidence("portfolio books 0; paper entries 0; allocation drift empty; no weight was written"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_correlation_drift(session: Session, operator: str, recorded_at: datetime) -> AdaptiveCorrelation:
    """Store NOT_EVALUATED. No correlation series is estimated."""
    name = _operator(operator)
    existing = session.scalar(
        select(AdaptiveCorrelation).where(AdaptiveCorrelation.rule_version == CORRELATION_VERSION)
    )
    if existing is not None:
        return existing
    allocation = record_allocation_drift(session, operator, recorded_at)
    correlations = _count(session, SubnetCorrelation)
    if allocation.state != "INSUFFICIENT_DATA" or allocation.allocation_drift is not None or correlations != 0:
        raise ConfigError("correlation")
    row = AdaptiveCorrelation(
        rule_version=CORRELATION_VERSION,
        state="NOT_EVALUATED",
        correlation_rows=0,
        shrinkage=None,
        evidence=_evidence("correlation rows 0; shrinkage empty; no covariance was estimated"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cost_drift(session: Session, operator: str, recorded_at: datetime) -> AdaptiveLiquidity:
    """Store FAIL. Stored impacts are counted and a zero is not used as cost drift."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveLiquidity).where(AdaptiveLiquidity.rule_version == LIQUIDITY_VERSION))
    if existing is not None:
        return existing
    correlation = record_correlation_drift(session, operator, recorded_at)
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
        correlation.state != "NOT_EVALUATED"
        or quotes <= 0
        or zeros + nulls + nonzero != quotes
        or zeros <= 0
        or nulls <= 0
        or nonzero != 0
        or issues <= 0
    ):
        raise ConfigError("liquidity")
    row = AdaptiveLiquidity(
        rule_version=LIQUIDITY_VERSION,
        state="FAIL",
        quote_rows=quotes,
        zero_impacts=zeros,
        null_impacts=nulls,
        nonzero_impacts=0,
        fee_identity_issues=issues,
        latency=None,
        evidence=_evidence(
            f"quote rows {quotes}; zero impacts {zeros}; null impacts {nulls}; nonzero impacts 0; "
            f"fee identity issues {issues}; latency empty; a stored zero is not cost drift"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_signal_drift(session: Session, operator: str, recorded_at: datetime) -> AdaptiveSignal:
    """Store NOT_EVALUATED. Features, regimes, and unvalidated signals are counted."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveSignal).where(AdaptiveSignal.rule_version == SIGNAL_VERSION))
    if existing is not None:
        return existing
    liquidity = record_cost_drift(session, operator, recorded_at)
    features = _count(session, TradingFeature)
    regimes = _count(session, MarketRegime)
    signals = _count(session, StrategySignal)
    unvalidated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "UNVALIDATED")
        )
        or 0
    )
    if liquidity.state != "FAIL" or features != 0 or regimes != 0 or signals <= 0 or unvalidated != signals:
        raise ConfigError("signal")
    row = AdaptiveSignal(
        rule_version=SIGNAL_VERSION,
        state="NOT_EVALUATED",
        feature_rows=0,
        regime_rows=0,
        signal_rows=signals,
        unvalidated_signals=unvalidated,
        evidence=_evidence(
            f"feature rows 0; regime rows 0; unvalidated signals {signals}; no distribution was stored"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_paper_gap(session: Session, operator: str, recorded_at: datetime) -> AdaptiveAttribution:
    """Store NOT_EVALUATED. Completed runs are counted and no cause is confirmed."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveAttribution).where(AdaptiveAttribution.rule_version == ATTRIBUTION_VERSION))
    if existing is not None:
        return existing
    signal = record_signal_drift(session, operator, recorded_at)
    runs = tuple(session.scalars(select(BacktestRun)))
    completed = tuple(row for row in runs if row.status == "completed")
    claims = sum(1 for row in runs if row.execution_enabled or row.result_is_performance)
    entries = _count(session, PaperEntry)
    if (
        signal.state != "NOT_EVALUATED"
        or len(runs) != len(completed)
        or not completed
        or claims != 0
        or entries != 0
    ):
        raise ConfigError("attribution")
    row = AdaptiveAttribution(
        rule_version=ATTRIBUTION_VERSION,
        state="NOT_EVALUATED",
        completed_runs=len(completed),
        performance_claims=0,
        paper_entries=0,
        confirmed_cause=None,
        evidence=_evidence(
            f"completed runs {len(completed)}; performance claims 0; paper entries 0; confirmed cause empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_change_reading(session: Session, operator: str, recorded_at: datetime) -> AdaptiveChange:
    """Store INSUFFICIENT_DATA. No change point, CUSUM, or confidence is written."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveChange).where(AdaptiveChange.rule_version == CHANGE_VERSION))
    if existing is not None:
        return existing
    attribution = record_paper_gap(session, operator, recorded_at)
    if attribution.state != "NOT_EVALUATED" or attribution.confirmed_cause is not None or attribution.paper_entries != 0:
        raise ConfigError("change")
    row = AdaptiveChange(
        rule_version=CHANGE_VERSION,
        state="INSUFFICIENT_DATA",
        closed_trades=0,
        cusum=None,
        confidence=None,
        evidence=_evidence("closed trades 0; CUSUM unavailable; confidence empty; no change point was invented"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_restriction_reading(session: Session, operator: str, recorded_at: datetime) -> AdaptiveRestriction:
    """Store not_authorized. No strategy status is changed."""
    name = _operator(operator)
    existing = session.scalar(
        select(AdaptiveRestriction).where(AdaptiveRestriction.rule_version == RESTRICTION_VERSION)
    )
    if existing is not None:
        return existing
    change = record_change_reading(session, operator, recorded_at)
    policies = _count(session, RiskPolicy)
    decisions = _count(session, RiskDecision)
    research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    if change.state != "INSUFFICIENT_DATA" or policies != 0 or decisions != 0 or research <= 0 or validated != 0:
        raise ConfigError("restriction")
    row = AdaptiveRestriction(
        rule_version=RESTRICTION_VERSION,
        state="not_authorized",
        risk_policies=0,
        risk_decisions=0,
        restriction_applied=False,
        evidence=_evidence(
            f"risk policies 0; risk decisions 0; research strategies {research}; no strategy was suspended"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_reallocation_proposal(session: Session, operator: str, recorded_at: datetime) -> AdaptiveReallocation:
    """Store not_authorized. No weight is proposed and no approval is stored."""
    name = _operator(operator)
    existing = session.scalar(
        select(AdaptiveReallocation).where(AdaptiveReallocation.rule_version == REALLOCATION_VERSION)
    )
    if existing is not None:
        return existing
    restriction = record_restriction_reading(session, operator, recorded_at)
    if restriction.state != "not_authorized" or restriction.restriction_applied:
        raise ConfigError("reallocation")
    row = AdaptiveReallocation(
        rule_version=REALLOCATION_VERSION,
        state="not_authorized",
        proposal_written=False,
        approved=False,
        reviewer_count=0,
        evidence=_evidence("proposal not written; approved false; reviewers 0; no weight was written"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_monitoring_certificate(session: Session, operator: str, recorded_at: datetime) -> AdaptiveCertification:
    """Store not_authorized. An insufficient sample and a failed cost reading are not a monitor certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(AdaptiveCertification).where(AdaptiveCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    proposal = record_reallocation_proposal(session, operator, recorded_at)
    degradation = session.scalar(
        select(AdaptiveDegradation).where(AdaptiveDegradation.rule_version == DEGRADATION_VERSION)
    )
    liquidity = session.scalar(select(AdaptiveLiquidity).where(AdaptiveLiquidity.rule_version == LIQUIDITY_VERSION))
    if (
        proposal.state != "not_authorized"
        or proposal.approved
        or degradation is None
        or liquidity is None
        or degradation.state != "INSUFFICIENT_DATA"
        or degradation.cusum is not None
        or liquidity.state != "FAIL"
        or liquidity.nonzero_impacts != 0
    ):
        raise ConfigError("certification")
    row = AdaptiveCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "degradation is INSUFFICIENT_DATA; liquidity is FAIL; reviewers 0; certified false; "
            "this reading does not certify a monitor"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_adaptive_stress(session: Session, operator: str, recorded_at: datetime) -> AdaptiveStress:
    """Store not_run. A clear signing scan does not change a quote or a strategy."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveStress).where(AdaptiveStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    certification = record_monitoring_certificate(session, operator, recorded_at)
    before = _quotes(session)
    research = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "RESEARCH")) or 0
    )
    offenders = signing_offenders()
    if certification.state != "not_authorized" or certification.certified or before <= 0 or research <= 0 or offenders:
        raise ConfigError("stress")
    row = AdaptiveStress(
        rule_version=STRESS_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        rows_changed=0,
        evidence=_evidence("signing scan clear; no quote was changed; a clear scan is not a drift test"),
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


def record_adaptive_assurance(session: Session, operator: str, recorded_at: datetime) -> AdaptiveAssurance:
    """Store not_authorized. The monitor is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(AdaptiveAssurance).where(AdaptiveAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    stress = record_adaptive_stress(session, operator, recorded_at)
    if stress.state != "not_run" or stress.injection_run or stress.rows_changed != 0:
        raise ConfigError("assurance")
    row = AdaptiveAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        activates_strategy=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify a monitor "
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
