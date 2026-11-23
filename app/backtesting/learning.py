"""Record one paper-outcome reading. No fill is reconciled."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.lifecycle import reactivate
from app.backtesting.paper_release import record_approval, record_release, record_security
from app.backtesting.research_orchestration import TEMPLATES
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btas import LiquidityEstimate, MarketRegime, SubnetCorrelation
from app.database.models.btbs import (
    BacktestOptimizationTrial,
    BacktestRun,
    CertificationResult,
    ChampionComparison,
    LearningAttribution,
    LearningCalibration,
    LearningChallenger,
    LearningCost,
    LearningDegradation,
    LearningFeedback,
    LearningGap,
    LearningGovernance,
    LearningLifecycle,
    LearningOutcome,
    LearningPortfolio,
    LearningSafeguard,
    MonitoringDrift,
    ResearchBudget,
    ResearchCampaign,
    ResearchChampion,
    ResearchDataset,
    ResearchHypothesis,
)
from app.database.models.btps import PaperAccount, PaperEntry, PaperFill, PaperLeg
from app.database.models.btrs import RiskDecision
from app.database.models.btss import SignalOutcome, Strategy, StrategySignal

OUTCOME_VERSION = "m23-outcome-v1"
ATTRIBUTION_VERSION = "m23-attribution-v1"
GAP_VERSION = "m23-gap-v1"
CALIBRATION_VERSION = "m23-calibration-v1"
COST_VERSION = "m23-cost-v1"
DEGRADATION_VERSION = "m23-degradation-v1"
FEEDBACK_VERSION = "m23-feedback-v1"
SAFEGUARD_VERSION = "m23-safeguard-v1"
PORTFOLIO_VERSION = "m23-portfolio-v1"
LIFECYCLE_VERSION = "m23-lifecycle-v1"
CHALLENGER_VERSION = "m23-challenger-v1"
GOVERNANCE_VERSION = "m23-governance-v1"
UNWRITTEN = "RETAIN,WATCH,REVIEW,REDUCE,SUSPEND,RETIREMENT_REVIEW,RETIRE"
GAP_DIMENSIONS = "backtest,paper,signal_timing,availability,fills,costs,liquidity,sizing,risk,regime,runtime,uncertainty"


def record_outcome(session: Session, operator: str, recorded_at: datetime) -> LearningOutcome:
    """Store unreconciled. Signal times stay on the signals and are not paper event times."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningOutcome).where(LearningOutcome.rule_version == OUTCOME_VERSION))
    if existing is not None:
        return existing
    accounts = _count(session, PaperAccount)
    journal = _count(session, PaperEntry)
    fills = _count(session, PaperFill)
    legs = _count(session, PaperLeg)
    unvalidated = _signals(session, StrategySignal.validation_status == "UNVALIDATED")
    validated = _signals(session, StrategySignal.validation_status == "VALIDATED")
    probable = _signals(session, StrategySignal.score_is_probability.is_(True))
    if accounts != 0 or journal != 0 or fills != 0 or legs != 0 or validated != 0 or probable != 0:
        raise ConfigError("outcome")
    fingerprint = _fingerprint()
    row = LearningOutcome(
        rule_version=OUTCOME_VERSION,
        state="unreconciled",
        paper_accounts=0,
        journal_entries=0,
        paper_fills=0,
        paper_legs=0,
        unvalidated_signals=unvalidated,
        validated_signals=0,
        probability_signals=0,
        event_time=None,
        observation_time=None,
        availability_time=None,
        fingerprint=fingerprint,
        evidence=(
            "paper accounts 0; journal entries 0; fills 0; legs 0; "
            f"unvalidated signals {unvalidated}; validated signals 0; score is not a probability; "
            "event time empty; observation time empty; availability time empty; "
            f"fingerprint {fingerprint}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if (
        _count(session, PaperAccount) != 0
        or _count(session, PaperEntry) != 0
        or _count(session, PaperFill) != 0
        or _count(session, PaperLeg) != 0
        or _signals(session, StrategySignal.validation_status == "VALIDATED") != 0
        or _signals(session, StrategySignal.validation_status == "UNVALIDATED") != unvalidated
    ):
        raise ConfigError("outcome")
    return row


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _signals(session: Session, clause) -> int:
    return int(session.scalar(select(func.count()).select_from(StrategySignal).where(clause)) or 0)


def record_attribution(session: Session, operator: str, recorded_at: datetime) -> LearningAttribution:
    """Store not_attributed. Run 82 stays a backtest and is not an attribution component."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningAttribution).where(LearningAttribution.rule_version == ATTRIBUTION_VERSION))
    if existing is not None:
        return existing
    outcome = record_outcome(session, operator, recorded_at)
    journal = _count(session, PaperEntry)
    regimes = _count(session, MarketRegime)
    stored = session.get(BacktestRun, 82)
    if outcome.state != "unreconciled" or journal != 0 or regimes != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("attribution")
    net = int(stored.net_pnl_rao)
    row = LearningAttribution(
        rule_version=ATTRIBUTION_VERSION,
        state="not_attributed",
        journal_entries=0,
        regime_rows=0,
        copied_run_id=None,
        strategy_return_rao=None,
        subnet_return_rao=None,
        regime_return_rao=None,
        allocation_return_rao=None,
        cost_rao=None,
        turnover=None,
        risk_contribution=None,
        drawdown_rao=None,
        liquidity_constraint_rao=None,
        interaction_rao=None,
        uncertainty=None,
        evidence=(
            "journal entries 0; regime rows 0; strategy, subnet, regime, allocation, cost, turnover, "
            "risk, drawdown, liquidity, and interaction components empty; uncertainty empty; "
            "run 82 is not an attribution"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    if again is None or int(again.net_pnl_rao) != net or _count(session, PaperEntry) != 0:
        raise ConfigError("attribution")
    return row


def record_gap(session: Session, operator: str, recorded_at: datetime) -> LearningGap:
    """Store not_compared. Run 82 stays a backtest. Execution quality is not claimed."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningGap).where(LearningGap.rule_version == GAP_VERSION))
    if existing is not None:
        return existing
    attribution = record_attribution(session, operator, recorded_at)
    observations = _count(session, PaperFill)
    stored = session.get(BacktestRun, 82)
    if attribution.state != "not_attributed" or observations != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("gap")
    net = int(stored.net_pnl_rao)
    row = LearningGap(
        rule_version=GAP_VERSION,
        state="not_compared",
        paper_observations=0,
        copied_run_id=None,
        uncertainty=None,
        execution_quality_claimed=False,
        measured=False,
        dimensions=GAP_DIMENSIONS,
        evidence=(
            "paper observations 0; run 82 is not a paper observation; uncertainty empty; "
            "execution quality is not claimed"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    if again is None or int(again.net_pnl_rao) != net or _count(session, PaperFill) != 0:
        raise ConfigError("gap")
    return row


def record_calibration(session: Session, operator: str, recorded_at: datetime) -> LearningCalibration:
    """Store NOT_EVALUATED. No probability, hit rate, or horizon is stored."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningCalibration).where(LearningCalibration.rule_version == CALIBRATION_VERSION))
    if existing is not None:
        return existing
    gap = record_gap(session, operator, recorded_at)
    outcomes = _count(session, SignalOutcome)
    probable = _signals(session, StrategySignal.score_is_probability.is_(True))
    if gap.state != "not_compared" or outcomes != 0 or probable != 0:
        raise ConfigError("calibration")
    row = LearningCalibration(
        rule_version=CALIBRATION_VERSION,
        state="NOT_EVALUATED",
        outcome_rows=0,
        probability_signals=0,
        hit_rate=None,
        horizon=None,
        calibration_error=None,
        discrimination=None,
        evidence=(
            "signal outcomes 0; score is not a probability; no hit rate is stored; no horizon is stored"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _count(session, SignalOutcome) != 0 or _signals(session, StrategySignal.score_is_probability.is_(True)) != 0:
        raise ConfigError("calibration")
    return row


def record_cost(session: Session, operator: str, recorded_at: datetime) -> LearningCost:
    """Store not_calibrated. A stored zero price impact is not a learned cost."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningCost).where(LearningCost.rule_version == COST_VERSION))
    if existing is not None:
        return existing
    calibration = record_calibration(session, operator, recorded_at)
    quotes = _count(session, LiquidityEstimate)
    nulls = _quotes(session, LiquidityEstimate.price_impact.is_(None))
    zeros = _quotes(session, LiquidityEstimate.price_impact == 0)
    fills = _count(session, PaperFill)
    if calibration.state != "NOT_EVALUATED" or quotes != 6 or nulls != 1 or zeros != 5 or fills != 0:
        raise ConfigError("cost")
    row = LearningCost(
        rule_version=COST_VERSION,
        state="not_calibrated",
        quote_rows=6,
        null_impacts=1,
        zero_impacts=5,
        learned_impact=None,
        calibrated_fills=0,
        evidence=(
            "quotes 6; null price impact 1; stored zero price impact 5; "
            "a stored zero is not learned price impact; no fill was calibrated"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _count(session, LiquidityEstimate) != 6 or _count(session, PaperFill) != 0 or row.learned_impact is not None:
        raise ConfigError("cost")
    return row


def record_degradation(session: Session, operator: str, recorded_at: datetime) -> LearningDegradation:
    """Store NOT_EVALUATED. The Mission 16 decision stays the safety reading."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningDegradation).where(LearningDegradation.rule_version == DEGRADATION_VERSION))
    if existing is not None:
        return existing
    cost = record_cost(session, operator, recorded_at)
    drift = _count(session, MonitoringDrift)
    closed = _count(session, PaperEntry)
    approval = record_approval(session, operator, recorded_at)
    decision = session.get(CertificationResult, approval.decision_id)
    if (
        cost.state != "not_calibrated"
        or drift != 0
        or closed != 0
        or decision is None
        or decision.state != "FAIL"
        or decision.execution_enabled
        or "://" in decision.evidence
    ):
        raise ConfigError("degradation")
    row = LearningDegradation(
        rule_version=DEGRADATION_VERSION,
        decision_id=decision.id,
        state="NOT_EVALUATED",
        drift_rows=0,
        closed_trades=0,
        sequential_statistic=None,
        false_alarm_rate=None,
        safety_state="FAIL",
        evidence=(
            "monitoring drift rows 0; closed paper trades 0; no sequential statistic is stored; "
            "no false-alarm rate is stored; safety reading is the Mission 16 decision FAIL"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("evidence")
    session.add(row)
    session.flush()
    if _count(session, MonitoringDrift) != 0 or _count(session, PaperEntry) != 0 or decision.state != "FAIL":
        raise ConfigError("degradation")
    return row


def record_feedback(session: Session, operator: str, recorded_at: datetime) -> LearningFeedback:
    """Store not_authorized. The four templates stay unbound and no paper outcome becomes a hypothesis."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningFeedback).where(LearningFeedback.rule_version == FEEDBACK_VERSION))
    if existing is not None:
        return existing
    degradation = record_degradation(session, operator, recorded_at)
    campaigns = _count(session, ResearchCampaign)
    hypotheses = _count(session, ResearchHypothesis)
    budgets = _count(session, ResearchBudget)
    if degradation.state != "NOT_EVALUATED" or campaigns != 0 or hypotheses != 0 or budgets != 0 or TEMPLATES != "hold_tao,buy_and_hold,momentum,mean_reversion":
        raise ConfigError("feedback")
    row = LearningFeedback(
        rule_version=FEEDBACK_VERSION,
        state="not_authorized",
        campaign_rows=0,
        bound_hypotheses=0,
        budget_rows=0,
        generated_from_paper=False,
        authorized=False,
        spent_trials=None,
        templates=TEMPLATES,
        evidence=(
            f"campaigns 0; templates {TEMPLATES} unbound; "
            "no hypothesis was generated from a paper outcome; budgets empty"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _count(session, ResearchCampaign) != 0 or _count(session, ResearchHypothesis) != 0 or _count(session, ResearchBudget) != 0:
        raise ConfigError("feedback")
    return row


def record_safeguard(session: Session, operator: str, recorded_at: datetime) -> LearningSafeguard:
    """Store sealed. The holdout stays unsearched and the gap is not validation evidence."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningSafeguard).where(LearningSafeguard.rule_version == SAFEGUARD_VERSION))
    if existing is not None:
        return existing
    feedback = record_feedback(session, operator, recorded_at)
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    trials = _count(session, BacktestOptimizationTrial)
    fills = _count(session, PaperFill)
    if feedback.state != "not_authorized" or len(gaps) != 1 or accepted != 0 or trials != 0 or fills != 0:
        raise ConfigError("safeguard")
    after_block, missing = gaps[0]
    row = LearningSafeguard(
        rule_version=SAFEGUARD_VERSION,
        state="sealed",
        holdout_searched=False,
        cross_subnet=False,
        significance=None,
        paper_period_reused=False,
        gap_after_block=after_block,
        gap_blocks=missing,
        accepted_datasets=0,
        trials=0,
        evidence=(
            f"holdout not searched; cross_subnet false; significance empty; "
            f"gap of {missing} blocks after {after_block} is not an untouched holdout; "
            "paper period absent"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _count(session, PaperFill) != 0 or _count(session, BacktestOptimizationTrial) != 0:
        raise ConfigError("safeguard")
    return row


def record_portfolio(session: Session, operator: str, recorded_at: datetime) -> LearningPortfolio:
    """Store NOT_EVALUATED. Correlation rows are 0 and virtual capital stays empty."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningPortfolio).where(LearningPortfolio.rule_version == PORTFOLIO_VERSION))
    if existing is not None:
        return existing
    safeguard = record_safeguard(session, operator, recorded_at)
    correlations = _count(session, SubnetCorrelation)
    if safeguard.state != "sealed" or correlations != 0:
        raise ConfigError("portfolio")
    row = LearningPortfolio(
        rule_version=PORTFOLIO_VERSION,
        state="NOT_EVALUATED",
        correlation_rows=0,
        covariance=None,
        diversification=None,
        concentration=None,
        turnover=None,
        tail_loss_rao=None,
        utility=None,
        virtual_capital_rao=None,
        evidence=(
            "correlation rows 0; covariance empty; diversification empty; concentration empty; "
            "turnover empty; tail loss empty; risk-adjusted utility empty; virtual capital empty"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _count(session, SubnetCorrelation) != 0 or row.virtual_capital_rao is not None:
        raise ConfigError("portfolio")
    return row


def record_lifecycle(session: Session, operator: str, recorded_at: datetime) -> LearningLifecycle:
    """Store not_recommended. The seven recommendation names are not written."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningLifecycle).where(LearningLifecycle.rule_version == LIFECYCLE_VERSION))
    if existing is not None:
        return existing
    portfolio = record_portfolio(session, operator, recorded_at)
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    approvals = int(session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0)
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if portfolio.state != "NOT_EVALUATED" or not refused or approvals != 0:
        raise ConfigError("lifecycle")
    row = LearningLifecycle(
        rule_version=LIFECYCLE_VERSION,
        state="not_recommended",
        recommendations_written=False,
        unwritten=UNWRITTEN,
        approving_decisions=0,
        evidence=(
            f"unwritten {UNWRITTEN}; reactivate raises approval; approving decisions 0"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    approvals_after = int(session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0)
    if after != before or any(status == "VALIDATED" for _, status in after) or approvals_after != 0:
        raise ConfigError("strategy")
    return row


def record_challenger(session: Session, operator: str, recorded_at: datetime) -> LearningChallenger:
    """Store not_compared. No champion is frozen and no challenger is promoted."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningChallenger).where(LearningChallenger.rule_version == CHALLENGER_VERSION))
    if existing is not None:
        return existing
    lifecycle = record_lifecycle(session, operator, recorded_at)
    champions = _count(session, ResearchChampion)
    comparisons = _count(session, ChampionComparison)
    stored = session.get(BacktestRun, 82)
    if lifecycle.state != "not_recommended" or champions != 0 or comparisons != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("challenger")
    net = int(stored.net_pnl_rao)
    row = LearningChallenger(
        rule_version=CHALLENGER_VERSION,
        state="not_compared",
        champion_frozen=False,
        challenger_proposed=False,
        promoted=False,
        champion_rows=0,
        comparison_rows=0,
        copied_run_id=None,
        virtual_capital_rao=None,
        evidence=(
            "no champion is frozen; no challenger is proposed; virtual capital empty; "
            "no promotion was granted; run 82 is not a challenger"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    if again is None or int(again.net_pnl_rao) != net or _count(session, ResearchChampion) != 0 or row.virtual_capital_rao is not None:
        raise ConfigError("challenger")
    return row


def record_governance(session: Session, operator: str, recorded_at: datetime) -> LearningGovernance:
    """Store FAIL. The signing scan and the Mission 16 decision do not authorize a release."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LearningGovernance).where(LearningGovernance.rule_version == GOVERNANCE_VERSION))
    if existing is not None:
        return existing
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    challenger = record_challenger(session, operator, recorded_at)
    release = record_release(session, operator, recorded_at)
    security = record_security(session, operator, recorded_at)
    decision = session.get(CertificationResult, security.decision_id)
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if (
        challenger.state != "not_compared"
        or release.state != "REJECTED"
        or release.governance_present
        or security.state != "FAIL"
        or not security.isolation_clear
        or security.governance_present
        or security.decision_state != "FAIL"
        or decision is None
        or decision.state != "FAIL"
        or decision.execution_enabled
        or "://" in decision.evidence
        or present
        or _count(session, PaperAccount) != 0
    ):
        raise ConfigError("governance")
    row = LearningGovernance(
        rule_version=GOVERNANCE_VERSION,
        decision_id=decision.id,
        state="FAIL",
        isolation_clear=True,
        governance_present=False,
        decision_state="FAIL",
        release_state="REJECTED",
        authorizes_release=False,
        evidence=(
            "signing scan clear; governance_gate FAIL; Mission 16 decision FAIL; "
            "release REJECTED; btbs.governance_versions is absent; "
            "learning does not authorize a release"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("evidence")
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    still_absent = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is None
    if after != before or any(status == "VALIDATED" for _, status in after) or not still_absent or _count(session, PaperAccount) != 0:
        raise ConfigError("strategy")
    return row


def _quotes(session: Session, clause) -> int:
    return int(session.scalar(select(func.count()).select_from(LiquidityEstimate).where(clause)) or 0)


def _fingerprint() -> str:
    payload = {
        "availability_time": None,
        "event_time": None,
        "fills": 0,
        "journal_entries": 0,
        "legs": 0,
        "observation_time": None,
        "paper_accounts": 0,
        "rule_version": OUTCOME_VERSION,
        "state": "unreconciled",
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
