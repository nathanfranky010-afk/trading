"""Read stored BTBS rows. These queries do not start a run."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.btss_read import dump_row
from app.database.models import Block, MarketRegime, OperationalIncident, SubnetPoolSnapshot
from app.database.models.base import whole_rao
from app.database.models.btbs import (
    AllocationMethod,
    BacktestDataManifest,
    BacktestEquityPoint,
    BacktestFill,
    BacktestMetric,
    BacktestOptimizationTrial,
    BacktestOrder,
    BacktestPosition,
    BacktestRun,
    BacktestStrategyVersion,
    BacktestValidationFold,
    BacktestWarning,
    ExperimentAttribution,
    PaperExperiment,
    PortfolioProposal,
    PortfolioVersion,
    PortfolioWeight,
    RebalanceDecision,
    ResearchComparison,
    ResearchDataset,
    ResearchHypothesis,
    StrategyCandidate,
    MonitoringAction,
    MonitoringBaseline,
    MonitoringDrift,
    MonitoringEvaluation,
    MonitoringLifecycle,
    MonitoringQuality,
    CertificationRequirement,
    CertificationResult,
    OperationalReview,
    CertificationRenewal,
    StrategyHealth,
    ResearchImprovement,
    ChampionComparison,
    PromotionRequest,
    OperationalRollback,
    ReliabilityReading,
    PortfolioDataset,
    PortfolioCovariance,
    CapitalEfficiency,
    PortfolioOptimization,
    PortfolioLiquidity,
    PortfolioRiskBudget,
    PortfolioRebalance,
    PortfolioStress,
    PortfolioValidation,
    PortfolioExperiment,
    StressDataset,
    TailRiskEstimate,
    StressScenario,
    LiquidityCrisis,
    ContagionReading,
    StressDrawdown,
    ProtectionReading,
    StressLink,
    StressValidation,
    StressRecovery,
    RegimeDataset,
    RegimeTaxonomy,
    RegimeClassification,
    RegimeTransition,
    RegimeForecast,
    RegimeSuitability,
    RegimePredictiveRisk,
    RegimeAdaptation,
    RegimeWalk,
    RegimeComparison,
    RegimeModelLifecycle,
    ResearchCampaign,
    ResearchHypothesisRegistry,
    ResearchWorkflow,
    ResearchBudget,
    ResearchExperiment,
    ResearchStatistic,
    ResearchPriority,
    ResearchCandidate,
    ResearchChampion,
    ResearchReproduction,
    ResearchPromotion,
    ResearchRecovery,
    PaperRelease,
    PaperReleaseEvidence,
    PaperReleaseApproval,
    PaperReleasePreflight,
    PaperReleaseShadow,
    PaperReleaseCanary,
    PaperReleaseActivation,
    PaperReleaseValidation,
    PaperReleaseSuspension,
    PaperReleaseLifecycle,
    PaperReleaseReliability,
    LearningOutcome,
    LearningAttribution,
    LearningGap,
    LearningCalibration,
    LearningCost,
    LearningDegradation,
    LearningFeedback,
    LearningSafeguard,
    LearningPortfolio,
    LearningLifecycle,
    LearningChallenger,
    AgentContract,
    AgentCoordinator,
    AgentProvenance,
    AgentResearch,
    AgentValidation,
    AgentAdversarial,
    AgentRiskReview,
    AgentAggregation,
    AgentDecision,
    AgentPermission,
    AgentReproduction,
    QaContract,
    QaBenchmark,
    QaEvidence,
    QaStatistics,
    QaIndependence,
    QaReliability,
    QaSecurity,
    QaDrift,
    QaPackage,
    QaLifecycle,
    QaIncident,
    TelemetryAnomaly,
    TelemetryCause,
    TelemetryChain,
    TelemetryContract,
    TelemetryImpact,
    TelemetryPaper,
    TelemetryRecovery,
    TelemetryResearch,
    TelemetrySlo,
    TelemetryTrace,
    RecoveryBackup,
    RecoveryContinuity,
    RecoveryDrill,
    RecoveryGovernance,
    RecoveryIngestion,
    RecoveryLedger,
    RecoveryObservation,
    RecoveryPlan,
    RecoveryRequirement,
    RecoveryResearch,
    RecoveryVerification,
    SecurityAgent,
    SecurityControl,
    SecurityData,
    SecurityIdentity,
    SecurityIsolation,
    SecurityMonitoring,
    SecurityRpc,
    SecuritySecret,
    SecuritySupply,
    SecurityTest,
    SecurityThreat,
    PerformanceBacktest,
    PerformanceCost,
    PerformanceDecision,
    PerformanceFeature,
    PerformanceForecast,
    PerformanceIngestion,
    PerformanceProfile,
    PerformanceRegression,
    PerformanceRequirement,
    PerformanceSchedule,
    PerformanceStorage,
    ReleaseBuild,
    ReleaseCertification,
    ReleaseCompatibility,
    ReleaseConfiguration,
    ReleaseGate,
    ReleaseIdentity,
    ReleaseMigration,
    ReleaseRecertification,
    ReleaseRollback,
    ReleaseRollout,
    ReleaseVerification,
    DataCertification,
    DataChainCheck,
    DataContract,
    DataCorrection,
    DataInvalidation,
    DataLineage,
    DataMarketCheck,
    DataQualityMetric,
    DataReconciliation,
    DataSubnetCheck,
    DataTemporalCheck,
    SimulationBacktest,
    SimulationCapacity,
    SimulationCertification,
    SimulationContract,
    SimulationFee,
    SimulationImpact,
    SimulationLatency,
    SimulationPaper,
    SimulationReplay,
    SimulationRobustness,
    SimulationSwap,
    ConstructionBudget,
    ConstructionCertification,
    ConstructionConcentration,
    ConstructionContract,
    ConstructionDependency,
    ConstructionEligibility,
    ConstructionLiquidity,
    ConstructionRegime,
    ConstructionStability,
    ConstructionTail,
    ConstructionTurnover,
    AdaptiveAllocation,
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
    IntegrationCertification,
    IntegrationConsistency,
    IntegrationContract,
    IntegrationGovernance,
    IntegrationIdempotency,
    IntegrationInvalidation,
    IntegrationLedger,
    IntegrationLineage,
    IntegrationObservability,
    IntegrationRecovery,
    IntegrationRelease,
    IntegrationReplay,
    ReliabilityCapacity,
    ReliabilityCertification,
    ReliabilityContinuity,
    ReliabilityContract,
    ReliabilityEndurance,
    ReliabilityIncident,
    ReliabilityIngestion,
    ReliabilityRecovery,
    ReliabilityRelease,
    ReliabilityRunbook,
    ReliabilityWorker,
    AcceptanceAdversarial,
    AcceptanceAgent,
    AcceptanceApplication,
    AcceptanceBoundary,
    AcceptanceCertification,
    AcceptanceEvidence,
    AcceptanceIdentity,
    AcceptanceMonitoring,
    AcceptanceRemediation,
    AcceptanceRisk,
    AcceptanceSupply,
    AcceptanceThreat,
    PlatformCandidate,
    PlatformData,
    PlatformDecision,
    PlatformDefect,
    PlatformEvidence,
    PlatformGovernance,
    PlatformHandover,
    PlatformIntegration,
    PlatformReliability,
    PlatformRequirement,
    PlatformResearch,
    PlatformRisk,
    PlatformSecurity,
    ClosureArchitecture,
    ClosureDecision,
    ClosureGovernance,
    ClosureOwnership,
    ClosureReconciliation,
    ClosureRehearsal,
    ClosureRelease,
    ClosureReliability,
    ClosureResearch,
    ClosureResidual,
    ClosureRisk,
    ClosureRunbook,
    ClosureSecurity,
)


def list_runs(
    session: Session,
    *,
    limit: int,
    cursor_id: int | None,
    started_from: datetime | None,
    started_to: datetime | None,
    strategy: str | None = None,
    status: str | None = None,
    netuid: int | None = None,
) -> tuple[list[BacktestRun], int | None]:
    query = select(BacktestRun).order_by(BacktestRun.id.desc())
    if cursor_id is not None:
        query = query.where(BacktestRun.id < cursor_id)
    if started_from is not None:
        query = query.where(BacktestRun.started_at >= started_from)
    if started_to is not None:
        query = query.where(BacktestRun.started_at <= started_to)
    if strategy:
        query = query.where(BacktestRun.strategy == strategy)
    if status:
        query = query.where(BacktestRun.status == status)
    if netuid is not None:
        query = query.where(BacktestRun.netuids.contains([netuid]))
    rows = list(session.scalars(query.limit(limit + 1)).all())
    page = rows[:limit]
    nxt = page[-1].id if len(rows) > limit else None
    return page, nxt


def run_row(session: Session, run_id: int) -> BacktestRun | None:
    return session.get(BacktestRun, run_id)


def metric_values(session: Session, run_ids: list[int]) -> dict[int, dict[str, object]]:
    """Stored metric values by run. A metric that was not applicable maps to None."""
    values: dict[int, dict[str, object]] = {run_id: {} for run_id in run_ids}
    if not run_ids:
        return values
    for row in session.scalars(select(BacktestMetric).where(BacktestMetric.run_id.in_(run_ids))):
        values[row.run_id][row.name] = row.value if row.applicable else None
    return values


def strategies(session: Session) -> list[str]:
    return [name for name in session.scalars(select(BacktestRun.strategy).where(BacktestRun.strategy.is_not(None)).distinct().order_by(BacktestRun.strategy))]


def block_times(session: Session, numbers: set[int]) -> dict[int, datetime]:
    if not numbers:
        return {}
    return {row.block_number: row.block_time for row in session.scalars(select(Block).where(Block.block_number.in_(numbers)))}


def metrics(session: Session, run_id: int) -> list[BacktestMetric]:
    return list(session.scalars(select(BacktestMetric).where(BacktestMetric.run_id == run_id).order_by(BacktestMetric.id)).all())


def equity(session: Session, run_id: int) -> list[BacktestEquityPoint]:
    return list(
        session.scalars(select(BacktestEquityPoint).where(BacktestEquityPoint.run_id == run_id).order_by(BacktestEquityPoint.as_of, BacktestEquityPoint.id)).all()
    )


def trades(session: Session, run_id: int) -> list[dict[str, object]]:
    orders = list(session.scalars(select(BacktestOrder).where(BacktestOrder.run_id == run_id).order_by(BacktestOrder.id)).all())
    if not orders:
        return []
    fills = list(session.scalars(select(BacktestFill).where(BacktestFill.order_id.in_([order.id for order in orders]))).all())
    grouped: dict[int, list[BacktestFill]] = {}
    for fill in fills:
        grouped.setdefault(fill.order_id, []).append(fill)
    return [{**dump_row(order), "fills": [dump_row(fill) for fill in grouped.get(order.id, [])]} for order in orders]


def strategy_snapshot(session: Session, run_id: int) -> dict:
    row = session.scalars(select(BacktestStrategyVersion).where(BacktestStrategyVersion.run_id == run_id)).first()
    if row is None or not isinstance(row.parameter_snapshot, dict):
        return {}
    return row.parameter_snapshot


def positions(session: Session, run_id: int) -> list[BacktestPosition]:
    return list(session.scalars(select(BacktestPosition).where(BacktestPosition.run_id == run_id).order_by(BacktestPosition.id)).all())


def tao_reserve(session: Session, lifecycle_id: int, block_number: int) -> int | None:
    row = session.scalars(
        select(SubnetPoolSnapshot).where(
            SubnetPoolSnapshot.lifecycle_id == lifecycle_id,
            SubnetPoolSnapshot.block_number == block_number,
        )
    ).first()
    return None if row is None else whole_rao(row.tao_reserve_rao)


def regime_count(session: Session, lifecycle_id: int, start_block: int, end_block: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(MarketRegime)
            .where(
                MarketRegime.lifecycle_id == lifecycle_id,
                MarketRegime.as_of_block.between(start_block, end_block),
            )
        )
        or 0
    )


def warnings(session: Session, run_id: int) -> list[BacktestWarning]:
    return list(session.scalars(select(BacktestWarning).where(BacktestWarning.run_id == run_id).order_by(BacktestWarning.id)).all())


def manifests(session: Session, run_id: int) -> list[BacktestDataManifest]:
    return list(session.scalars(select(BacktestDataManifest).where(BacktestDataManifest.run_id == run_id).order_by(BacktestDataManifest.id)).all())


def folds(session: Session, run_id: int) -> list[BacktestValidationFold]:
    return list(
        session.scalars(select(BacktestValidationFold).where(BacktestValidationFold.run_id == run_id).order_by(BacktestValidationFold.fold_index)).all()
    )


def research_datasets(session: Session) -> list[ResearchDataset]:
    return list(session.scalars(select(ResearchDataset).order_by(ResearchDataset.id)).all())


def research_hypotheses(session: Session) -> list[ResearchHypothesis]:
    return list(session.scalars(select(ResearchHypothesis).order_by(ResearchHypothesis.id)).all())


def research_comparisons(session: Session) -> list[ResearchComparison]:
    return list(session.scalars(select(ResearchComparison).order_by(ResearchComparison.id)).all())


def strategy_candidates(session: Session) -> list[StrategyCandidate]:
    return list(session.scalars(select(StrategyCandidate).order_by(StrategyCandidate.id)).all())


def portfolio_versions(session: Session) -> list[PortfolioVersion]:
    return list(session.scalars(select(PortfolioVersion).order_by(PortfolioVersion.id)).all())


def portfolio_weights(session: Session) -> list[PortfolioWeight]:
    return list(session.scalars(select(PortfolioWeight).order_by(PortfolioWeight.id)).all())


def allocation_methods(session: Session) -> list[AllocationMethod]:
    return list(session.scalars(select(AllocationMethod).order_by(AllocationMethod.id)).all())


def portfolio_proposals(session: Session) -> list[PortfolioProposal]:
    return list(session.scalars(select(PortfolioProposal).order_by(PortfolioProposal.id)).all())


def rebalance_decisions(session: Session) -> list[RebalanceDecision]:
    return list(session.scalars(select(RebalanceDecision).order_by(RebalanceDecision.id)).all())


def paper_experiments(session: Session) -> list[PaperExperiment]:
    return list(session.scalars(select(PaperExperiment).order_by(PaperExperiment.id)).all())


def experiment_attributions(session: Session) -> list[ExperimentAttribution]:
    return list(session.scalars(select(ExperimentAttribution).order_by(ExperimentAttribution.id)).all())


def monitoring_baselines(session: Session) -> list[MonitoringBaseline]:
    return list(session.scalars(select(MonitoringBaseline).order_by(MonitoringBaseline.id)).all())


def monitoring_evaluations(session: Session) -> list[MonitoringEvaluation]:
    return list(session.scalars(select(MonitoringEvaluation).order_by(MonitoringEvaluation.id)).all())


def monitoring_drift(session: Session) -> list[MonitoringDrift]:
    return list(session.scalars(select(MonitoringDrift).order_by(MonitoringDrift.id)).all())


def monitoring_quality(session: Session) -> list[MonitoringQuality]:
    return list(session.scalars(select(MonitoringQuality).order_by(MonitoringQuality.id)).all())


def monitoring_actions(session: Session) -> list[MonitoringAction]:
    return list(session.scalars(select(MonitoringAction).order_by(MonitoringAction.id)).all())


def monitoring_lifecycles(session: Session) -> list[MonitoringLifecycle]:
    return list(session.scalars(select(MonitoringLifecycle).order_by(MonitoringLifecycle.id)).all())


def open_incidents(session: Session) -> list[OperationalIncident]:
    return list(
        session.scalars(
            select(OperationalIncident).where(OperationalIncident.state.in_(("open", "acknowledged"))).order_by(OperationalIncident.id)
        ).all()
    )


def certification_requirements(session: Session) -> list[CertificationRequirement]:
    return list(session.scalars(select(CertificationRequirement).order_by(CertificationRequirement.id)).all())


def certification_results(session: Session) -> list[CertificationResult]:
    return list(session.scalars(select(CertificationResult).order_by(CertificationResult.id)).all())


def operations(session: Session) -> list[tuple[str, str, str]]:
    """Stored operational rows. An empty list is an empty section."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(OperationalReview).order_by(OperationalReview.id)):
        rows.append(("review", row.btas_status, f"lag {row.lag_blocks}"))
    for row in session.scalars(select(CertificationRenewal).order_by(CertificationRenewal.id)):
        rows.append(("renewal", row.state, row.evidence))
    for row in session.scalars(select(StrategyHealth).order_by(StrategyHealth.id)):
        rows.append(("health", row.status, row.evidence))
    for row in session.scalars(select(ResearchImprovement).order_by(ResearchImprovement.id)):
        rows.append(("improvement", row.status, row.evidence))
    for row in session.scalars(select(ChampionComparison).order_by(ChampionComparison.id)):
        rows.append(("comparison", row.state, row.evidence))
    for row in session.scalars(select(PromotionRequest).order_by(PromotionRequest.id)):
        rows.append(("promotion", row.state, row.evidence))
    for row in session.scalars(select(OperationalRollback).order_by(OperationalRollback.id)):
        rows.append(("rollback", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityReading).order_by(ReliabilityReading.id)):
        rows.append(("reliability", row.recovery_time, row.evidence))
    return rows


def portfolio_intelligence(session: Session) -> list[tuple[str, str, str]]:
    """Stored portfolio-intelligence rows. An empty list is an empty section."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(PortfolioDataset).order_by(PortfolioDataset.id)):
        rows.append(("dataset", row.status, row.evidence))
    for row in session.scalars(select(PortfolioCovariance).order_by(PortfolioCovariance.id)):
        rows.append(("covariance", row.status, row.evidence))
    for row in session.scalars(select(CapitalEfficiency).order_by(CapitalEfficiency.id)):
        rows.append(("efficiency", row.status, row.evidence))
    for row in session.scalars(select(PortfolioOptimization).order_by(PortfolioOptimization.method)):
        rows.append((row.method, row.status, row.evidence))
    for row in session.scalars(select(PortfolioLiquidity).order_by(PortfolioLiquidity.id)):
        rows.append(("liquidity", row.status, row.evidence))
    for row in session.scalars(select(PortfolioRiskBudget).order_by(PortfolioRiskBudget.id)):
        rows.append(("risk budget", row.state, row.evidence))
    for row in session.scalars(select(PortfolioRebalance).order_by(PortfolioRebalance.id)):
        rows.append(("rebalance", row.state, row.evidence))
    for row in session.scalars(select(PortfolioStress).order_by(PortfolioStress.id)):
        rows.append(("stress", row.state, row.evidence))
    for row in session.scalars(select(PortfolioValidation).order_by(PortfolioValidation.id)):
        rows.append(("validation", row.state, row.evidence))
    for row in session.scalars(select(PortfolioExperiment).order_by(PortfolioExperiment.id)):
        rows.append(("experiment", row.state, row.evidence))
    return rows


def stress(session: Session) -> list[tuple[str, str, str]]:
    """Stored stress rows. An empty list is an empty section."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(StressDataset).order_by(StressDataset.id)):
        rows.append(("dataset", row.status, row.evidence))
    for row in session.scalars(select(TailRiskEstimate).order_by(TailRiskEstimate.id)):
        rows.append(("tail risk", row.status, row.evidence))
    for row in session.scalars(select(StressScenario).order_by(StressScenario.id)):
        rows.append(("scenarios", row.state, row.evidence))
    for row in session.scalars(select(LiquidityCrisis).order_by(LiquidityCrisis.id)):
        rows.append(("liquidity crisis", row.status, row.evidence))
    for row in session.scalars(select(ContagionReading).order_by(ContagionReading.id)):
        rows.append(("contagion", row.status, row.evidence))
    for row in session.scalars(select(StressDrawdown).order_by(StressDrawdown.id)):
        rows.append(("drawdown", row.status, row.evidence))
    for row in session.scalars(select(ProtectionReading).order_by(ProtectionReading.id)):
        rows.append(("protection", row.state, row.evidence))
    for row in session.scalars(select(StressLink).order_by(StressLink.id)):
        rows.append(("link", row.state, row.evidence))
    for row in session.scalars(select(StressValidation).order_by(StressValidation.id)):
        rows.append(("validation", row.status, row.evidence))
    for row in session.scalars(select(StressRecovery).order_by(StressRecovery.id)):
        rows.append(("recovery", row.recovery_time, row.evidence))
    return rows


def regime(session: Session) -> list[tuple[str, str, str]]:
    """Stored regime rows. An empty list is an empty section."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(RegimeDataset).order_by(RegimeDataset.id)):
        rows.append(("dataset", row.status, row.evidence))
    for row in session.scalars(select(RegimeTaxonomy).order_by(RegimeTaxonomy.id)):
        rows.append(("taxonomy", row.status, row.evidence))
    for row in session.scalars(select(RegimeClassification).order_by(RegimeClassification.id)):
        rows.append(("classification", row.status, row.evidence))
    for row in session.scalars(select(RegimeTransition).order_by(RegimeTransition.id)):
        rows.append(("transitions", row.state, row.evidence))
    for row in session.scalars(select(RegimeForecast).order_by(RegimeForecast.id)):
        rows.append(("forecast", row.status, row.evidence))
    for row in session.scalars(select(RegimeSuitability).order_by(RegimeSuitability.id)):
        rows.append(("suitability", row.status, row.evidence))
    for row in session.scalars(select(RegimePredictiveRisk).order_by(RegimePredictiveRisk.id)):
        rows.append(("predictive risk", row.status, row.evidence))
    for row in session.scalars(select(RegimeAdaptation).order_by(RegimeAdaptation.id)):
        rows.append(("adaptation", row.state, row.evidence))
    for row in session.scalars(select(RegimeWalk).order_by(RegimeWalk.id)):
        rows.append(("walk-forward", row.state, row.evidence))
    for row in session.scalars(select(RegimeComparison).order_by(RegimeComparison.id)):
        rows.append(("comparison", row.state, row.evidence))
    for row in session.scalars(select(RegimeModelLifecycle).order_by(RegimeModelLifecycle.id)):
        rows.append(("lifecycle", row.state, row.evidence))
    return rows


def orchestration(session: Session) -> list[tuple[str, str, str]]:
    """Missions 21, 24, and 25 no longer record. The page shows a superseded notice."""
    return []
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(ResearchCampaign).order_by(ResearchCampaign.id)):
        rows.append(("campaign", row.state, row.evidence))
    for row in session.scalars(select(ResearchHypothesisRegistry).order_by(ResearchHypothesisRegistry.id)):
        rows.append(("hypotheses", row.state, row.evidence))
    for row in session.scalars(select(ResearchWorkflow).order_by(ResearchWorkflow.id)):
        rows.append(("workflow", row.state, row.evidence))
    for row in session.scalars(select(ResearchBudget).order_by(ResearchBudget.id)):
        rows.append(("resources", row.state, row.evidence))
    for row in session.scalars(select(ResearchExperiment).order_by(ResearchExperiment.id)):
        rows.append(("experiment", row.state, row.evidence))
    for row in session.scalars(select(ResearchStatistic).order_by(ResearchStatistic.id)):
        rows.append(("statistics", row.state, row.evidence))
    for row in session.scalars(select(ResearchPriority).order_by(ResearchPriority.id)):
        rows.append(("priority", row.state, row.evidence))
    for row in session.scalars(select(ResearchCandidate).order_by(ResearchCandidate.id)):
        rows.append(("candidate", row.state, row.evidence))
    for row in session.scalars(select(ResearchChampion).order_by(ResearchChampion.id)):
        rows.append(("comparison", row.state, row.evidence))
    for row in session.scalars(select(ResearchReproduction).order_by(ResearchReproduction.id)):
        rows.append(("reproduction", row.state, row.evidence))
    for row in session.scalars(select(ResearchPromotion).order_by(ResearchPromotion.id)):
        rows.append(("promotion", row.state, row.evidence))
    for row in session.scalars(select(ResearchRecovery).order_by(ResearchRecovery.id)):
        rows.append(("recovery", row.state, row.evidence))
    return rows


def release(session: Session) -> list[tuple[str, str, str]]:
    """Stored paper-release rows. An empty list is an empty section."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(PaperRelease).order_by(PaperRelease.id)):
        rows.append(("release", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseEvidence).order_by(PaperReleaseEvidence.id)):
        rows.append(("evidence", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseApproval).order_by(PaperReleaseApproval.id)):
        rows.append(("approval", row.state, row.evidence))
    for row in session.scalars(select(PaperReleasePreflight).order_by(PaperReleasePreflight.id)):
        rows.append(("preflight", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseShadow).order_by(PaperReleaseShadow.id)):
        rows.append(("shadow", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseCanary).order_by(PaperReleaseCanary.id)):
        rows.append(("canary", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseActivation).order_by(PaperReleaseActivation.id)):
        rows.append(("activation", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseValidation).order_by(PaperReleaseValidation.id)):
        rows.append(("validation", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseSuspension).order_by(PaperReleaseSuspension.id)):
        rows.append(("suspension", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseLifecycle).order_by(PaperReleaseLifecycle.id)):
        rows.append(("lifecycle", row.state, row.evidence))
    for row in session.scalars(select(PaperReleaseReliability).order_by(PaperReleaseReliability.id)):
        rows.append(("reliability", row.state, row.evidence))
    return rows


def learning(session: Session) -> list[tuple[str, str, str]]:
    """Stored learning rows. An empty list is an empty section."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(LearningOutcome).order_by(LearningOutcome.id)):
        rows.append(("outcome", row.state, row.evidence))
    for row in session.scalars(select(LearningAttribution).order_by(LearningAttribution.id)):
        rows.append(("attribution", row.state, row.evidence))
    for row in session.scalars(select(LearningGap).order_by(LearningGap.id)):
        rows.append(("gap", row.state, row.evidence))
    for row in session.scalars(select(LearningCalibration).order_by(LearningCalibration.id)):
        rows.append(("calibration", row.state, row.evidence))
    for row in session.scalars(select(LearningCost).order_by(LearningCost.id)):
        rows.append(("cost", row.state, row.evidence))
    for row in session.scalars(select(LearningDegradation).order_by(LearningDegradation.id)):
        rows.append(("degradation", row.state, row.evidence))
    for row in session.scalars(select(LearningFeedback).order_by(LearningFeedback.id)):
        rows.append(("feedback", row.state, row.evidence))
    for row in session.scalars(select(LearningSafeguard).order_by(LearningSafeguard.id)):
        rows.append(("safeguard", row.state, row.evidence))
    for row in session.scalars(select(LearningPortfolio).order_by(LearningPortfolio.id)):
        rows.append(("portfolio", row.state, row.evidence))
    for row in session.scalars(select(LearningLifecycle).order_by(LearningLifecycle.id)):
        rows.append(("lifecycle", row.state, row.evidence))
    for row in session.scalars(select(LearningChallenger).order_by(LearningChallenger.id)):
        rows.append(("challenger", row.state, row.evidence))
    return rows


def agents(session: Session) -> list[tuple[str, str, str]]:
    """Missions 21, 24, and 25 no longer record. The page shows a superseded notice."""
    return []
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(AgentContract).order_by(AgentContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(AgentCoordinator).order_by(AgentCoordinator.id)):
        rows.append(("coordinator", row.state, row.evidence))
    for row in session.scalars(select(AgentProvenance).order_by(AgentProvenance.id)):
        rows.append(("provenance", row.state, row.evidence))
    for row in session.scalars(select(AgentResearch).order_by(AgentResearch.id)):
        rows.append(("research", row.state, row.evidence))
    for row in session.scalars(select(AgentValidation).order_by(AgentValidation.id)):
        rows.append(("validation", row.state, row.evidence))
    for row in session.scalars(select(AgentAdversarial).order_by(AgentAdversarial.id)):
        rows.append(("adversarial", row.state, row.evidence))
    for row in session.scalars(select(AgentRiskReview).order_by(AgentRiskReview.id)):
        rows.append(("risk", row.state, row.evidence))
    for row in session.scalars(select(AgentAggregation).order_by(AgentAggregation.id)):
        rows.append(("aggregation", row.state, row.evidence))
    for row in session.scalars(select(AgentDecision).order_by(AgentDecision.id)):
        rows.append(("decision", row.state, row.evidence))
    for row in session.scalars(select(AgentPermission).order_by(AgentPermission.id)):
        rows.append(("permission", row.state, row.evidence))
    for row in session.scalars(select(AgentReproduction).order_by(AgentReproduction.id)):
        rows.append(("reproduction", row.state, row.evidence))
    return rows


def quality(session: Session) -> list[tuple[str, str, str]]:
    """Missions 21, 24, and 25 no longer record. The page shows a superseded notice."""
    return []
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(QaContract).order_by(QaContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(QaBenchmark).order_by(QaBenchmark.id)):
        rows.append(("benchmark", row.state, row.evidence))
    for row in session.scalars(select(QaEvidence).order_by(QaEvidence.id)):
        rows.append(("evidence", row.state, row.evidence))
    for row in session.scalars(select(QaStatistics).order_by(QaStatistics.id)):
        rows.append(("statistics", row.state, row.evidence))
    for row in session.scalars(select(QaIndependence).order_by(QaIndependence.id)):
        rows.append(("independence", row.state, row.evidence))
    for row in session.scalars(select(QaReliability).order_by(QaReliability.id)):
        rows.append(("reliability", row.state, row.evidence))
    for row in session.scalars(select(QaSecurity).order_by(QaSecurity.id)):
        rows.append(("security", row.state, row.evidence))
    for row in session.scalars(select(QaDrift).order_by(QaDrift.id)):
        rows.append(("drift", row.state, row.evidence))
    for row in session.scalars(select(QaPackage).order_by(QaPackage.id)):
        rows.append(("package", row.state, row.evidence))
    for row in session.scalars(select(QaLifecycle).order_by(QaLifecycle.id)):
        rows.append(("lifecycle", row.state, row.evidence))
    for row in session.scalars(select(QaIncident).order_by(QaIncident.id)):
        rows.append(("incident", row.state, row.evidence))
    return rows


def observability(session: Session) -> list[tuple[str, str, str]]:
    """Stored observability rows through the service-objective reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(TelemetryContract).order_by(TelemetryContract.id)):
        rows.append(("telemetry", row.state, row.evidence))
    for row in session.scalars(select(TelemetryTrace).order_by(TelemetryTrace.id)):
        rows.append(("trace", row.state, row.evidence))
    for row in session.scalars(select(TelemetryChain).order_by(TelemetryChain.id)):
        rows.append(("chain", row.state, row.evidence))
    for row in session.scalars(select(TelemetryResearch).order_by(TelemetryResearch.id)):
        rows.append(("research", row.state, row.evidence))
    for row in session.scalars(select(TelemetryPaper).order_by(TelemetryPaper.id)):
        rows.append(("paper", row.state, row.evidence))
    for row in session.scalars(select(TelemetryAnomaly).order_by(TelemetryAnomaly.id)):
        rows.append(("anomaly", row.state, row.evidence))
    for row in session.scalars(select(TelemetryCause).order_by(TelemetryCause.id)):
        rows.append(("cause", row.state, row.evidence))
    for row in session.scalars(select(TelemetryImpact).order_by(TelemetryImpact.id)):
        rows.append(("impact", row.state, row.evidence))
    for row in session.scalars(select(TelemetryRecovery).order_by(TelemetryRecovery.id)):
        rows.append(("recovery", row.state, row.evidence))
    for row in session.scalars(select(TelemetrySlo).order_by(TelemetrySlo.id)):
        rows.append(("slo", row.state, row.evidence))
    return rows


def disaster(session: Session) -> list[tuple[str, str, str]]:
    """Stored disaster-recovery rows through the observability reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(RecoveryRequirement).order_by(RecoveryRequirement.id)):
        rows.append(("requirements", row.state, row.evidence))
    for row in session.scalars(select(RecoveryBackup).order_by(RecoveryBackup.id)):
        rows.append(("backup", row.state, row.evidence))
    for row in session.scalars(select(RecoveryIngestion).order_by(RecoveryIngestion.id)):
        rows.append(("ingestion", row.state, row.evidence))
    for row in session.scalars(select(RecoveryResearch).order_by(RecoveryResearch.id)):
        rows.append(("research", row.state, row.evidence))
    for row in session.scalars(select(RecoveryLedger).order_by(RecoveryLedger.id)):
        rows.append(("ledger", row.state, row.evidence))
    for row in session.scalars(select(RecoveryGovernance).order_by(RecoveryGovernance.id)):
        rows.append(("governance", row.state, row.evidence))
    for row in session.scalars(select(RecoveryPlan).order_by(RecoveryPlan.id)):
        rows.append(("plan", row.state, row.evidence))
    for row in session.scalars(select(RecoveryVerification).order_by(RecoveryVerification.id)):
        rows.append(("verification", row.state, row.evidence))
    for row in session.scalars(select(RecoveryDrill).order_by(RecoveryDrill.id)):
        rows.append(("drill", row.state, row.evidence))
    for row in session.scalars(select(RecoveryContinuity).order_by(RecoveryContinuity.id)):
        rows.append(("continuity", row.state, row.evidence))
    for row in session.scalars(select(RecoveryObservation).order_by(RecoveryObservation.id)):
        rows.append(("observability", row.state, row.evidence))
    return rows


def security_assurance(session: Session) -> list[tuple[str, str, str]]:
    """Stored security-assurance rows through the adversarial reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(SecurityThreat).order_by(SecurityThreat.id)):
        rows.append(("threat", row.state, row.evidence))
    for row in session.scalars(select(SecurityIdentity).order_by(SecurityIdentity.id)):
        rows.append(("identity", row.state, row.evidence))
    for row in session.scalars(select(SecurityIsolation).order_by(SecurityIsolation.id)):
        rows.append(("isolation", row.state, row.evidence))
    for row in session.scalars(select(SecuritySecret).order_by(SecuritySecret.id)):
        rows.append(("secrets", row.state, row.evidence))
    for row in session.scalars(select(SecuritySupply).order_by(SecuritySupply.id)):
        rows.append(("supply", row.state, row.evidence))
    for row in session.scalars(select(SecurityAgent).order_by(SecurityAgent.id)):
        rows.append(("agent", row.state, row.evidence))
    for row in session.scalars(select(SecurityData).order_by(SecurityData.id)):
        rows.append(("data", row.state, row.evidence))
    for row in session.scalars(select(SecurityRpc).order_by(SecurityRpc.id)):
        rows.append(("rpc", row.state, row.evidence))
    for row in session.scalars(select(SecurityControl).order_by(SecurityControl.id)):
        rows.append(("control", row.state, row.evidence))
    for row in session.scalars(select(SecurityMonitoring).order_by(SecurityMonitoring.id)):
        rows.append(("monitoring", row.state, row.evidence))
    for row in session.scalars(select(SecurityTest).order_by(SecurityTest.id)):
        rows.append(("testing", row.state, row.evidence))
    return rows


def performance(session: Session) -> list[tuple[str, str, str]]:
    """Stored performance rows through the regression reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(PerformanceRequirement).order_by(PerformanceRequirement.id)):
        rows.append(("requirements", row.state, row.evidence))
    for row in session.scalars(select(PerformanceProfile).order_by(PerformanceProfile.id)):
        rows.append(("profile", row.state, row.evidence))
    for row in session.scalars(select(PerformanceStorage).order_by(PerformanceStorage.id)):
        rows.append(("storage", row.state, row.evidence))
    for row in session.scalars(select(PerformanceIngestion).order_by(PerformanceIngestion.id)):
        rows.append(("ingestion", row.state, row.evidence))
    for row in session.scalars(select(PerformanceFeature).order_by(PerformanceFeature.id)):
        rows.append(("features", row.state, row.evidence))
    for row in session.scalars(select(PerformanceBacktest).order_by(PerformanceBacktest.id)):
        rows.append(("backtest", row.state, row.evidence))
    for row in session.scalars(select(PerformanceSchedule).order_by(PerformanceSchedule.id)):
        rows.append(("schedule", row.state, row.evidence))
    for row in session.scalars(select(PerformanceDecision).order_by(PerformanceDecision.id)):
        rows.append(("decisions", row.state, row.evidence))
    for row in session.scalars(select(PerformanceForecast).order_by(PerformanceForecast.id)):
        rows.append(("forecast", row.state, row.evidence))
    for row in session.scalars(select(PerformanceCost).order_by(PerformanceCost.id)):
        rows.append(("cost", row.state, row.evidence))
    for row in session.scalars(select(PerformanceRegression).order_by(PerformanceRegression.id)):
        rows.append(("regression", row.state, row.evidence))
    return rows


def release_engineering(session: Session) -> list[tuple[str, str, str]]:
    """Stored release rows through the recertification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(ReleaseIdentity).order_by(ReleaseIdentity.id)):
        rows.append(("identity", row.state, row.evidence))
    for row in session.scalars(select(ReleaseBuild).order_by(ReleaseBuild.id)):
        rows.append(("build", row.state, row.evidence))
    for row in session.scalars(select(ReleaseConfiguration).order_by(ReleaseConfiguration.id)):
        rows.append(("configuration", row.state, row.evidence))
    for row in session.scalars(select(ReleaseCompatibility).order_by(ReleaseCompatibility.id)):
        rows.append(("compatibility", row.state, row.evidence))
    for row in session.scalars(select(ReleaseMigration).order_by(ReleaseMigration.id)):
        rows.append(("migration", row.state, row.evidence))
    for row in session.scalars(select(ReleaseGate).order_by(ReleaseGate.id)):
        rows.append(("gates", row.state, row.evidence))
    for row in session.scalars(select(ReleaseCertification).order_by(ReleaseCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    for row in session.scalars(select(ReleaseRollout).order_by(ReleaseRollout.id)):
        rows.append(("rollout", row.state, row.evidence))
    for row in session.scalars(select(ReleaseVerification).order_by(ReleaseVerification.id)):
        rows.append(("verification", row.state, row.evidence))
    for row in session.scalars(select(ReleaseRollback).order_by(ReleaseRollback.id)):
        rows.append(("rollback", row.state, row.evidence))
    for row in session.scalars(select(ReleaseRecertification).order_by(ReleaseRecertification.id)):
        rows.append(("recertification", row.state, row.evidence))
    return rows


def historical_data(session: Session) -> list[tuple[str, str, str]]:
    """Stored historical-data rows through the invalidation reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(DataContract).order_by(DataContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(DataChainCheck).order_by(DataChainCheck.id)):
        rows.append(("chain", row.state, row.evidence))
    for row in session.scalars(select(DataMarketCheck).order_by(DataMarketCheck.id)):
        rows.append(("market", row.state, row.evidence))
    for row in session.scalars(select(DataSubnetCheck).order_by(DataSubnetCheck.id)):
        rows.append(("subnet", row.state, row.evidence))
    for row in session.scalars(select(DataTemporalCheck).order_by(DataTemporalCheck.id)):
        rows.append(("temporal", row.state, row.evidence))
    for row in session.scalars(select(DataReconciliation).order_by(DataReconciliation.id)):
        rows.append(("reconciliation", row.state, row.evidence))
    for row in session.scalars(select(DataCorrection).order_by(DataCorrection.id)):
        rows.append(("correction", row.state, row.evidence))
    for row in session.scalars(select(DataLineage).order_by(DataLineage.id)):
        rows.append(("lineage", row.state, row.evidence))
    for row in session.scalars(select(DataQualityMetric).order_by(DataQualityMetric.id)):
        rows.append(("metrics", row.state, row.evidence))
    for row in session.scalars(select(DataCertification).order_by(DataCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    for row in session.scalars(select(DataInvalidation).order_by(DataInvalidation.id)):
        rows.append(("invalidation", row.state, row.evidence))
    return rows


def execution_simulation(session: Session) -> list[tuple[str, str, str]]:
    """Stored execution-simulation rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(SimulationContract).order_by(SimulationContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(SimulationSwap).order_by(SimulationSwap.id)):
        rows.append(("swap", row.state, row.evidence))
    for row in session.scalars(select(SimulationImpact).order_by(SimulationImpact.id)):
        rows.append(("impact", row.state, row.evidence))
    for row in session.scalars(select(SimulationFee).order_by(SimulationFee.id)):
        rows.append(("fee", row.state, row.evidence))
    for row in session.scalars(select(SimulationLatency).order_by(SimulationLatency.id)):
        rows.append(("latency", row.state, row.evidence))
    for row in session.scalars(select(SimulationReplay).order_by(SimulationReplay.id)):
        rows.append(("replay", row.state, row.evidence))
    for row in session.scalars(select(SimulationBacktest).order_by(SimulationBacktest.id)):
        rows.append(("backtest", row.state, row.evidence))
    for row in session.scalars(select(SimulationPaper).order_by(SimulationPaper.id)):
        rows.append(("paper", row.state, row.evidence))
    for row in session.scalars(select(SimulationRobustness).order_by(SimulationRobustness.id)):
        rows.append(("robustness", row.state, row.evidence))
    for row in session.scalars(select(SimulationCapacity).order_by(SimulationCapacity.id)):
        rows.append(("capacity", row.state, row.evidence))
    for row in session.scalars(select(SimulationCertification).order_by(SimulationCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def portfolio_construction(session: Session) -> list[tuple[str, str, str]]:
    """Stored portfolio-construction rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(ConstructionContract).order_by(ConstructionContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(ConstructionEligibility).order_by(ConstructionEligibility.id)):
        rows.append(("eligibility", row.state, row.evidence))
    for row in session.scalars(select(ConstructionDependency).order_by(ConstructionDependency.id)):
        rows.append(("dependency", row.state, row.evidence))
    for row in session.scalars(select(ConstructionBudget).order_by(ConstructionBudget.id)):
        rows.append(("budget", row.state, row.evidence))
    for row in session.scalars(select(ConstructionLiquidity).order_by(ConstructionLiquidity.id)):
        rows.append(("liquidity", row.state, row.evidence))
    for row in session.scalars(select(ConstructionConcentration).order_by(ConstructionConcentration.id)):
        rows.append(("concentration", row.state, row.evidence))
    for row in session.scalars(select(ConstructionTurnover).order_by(ConstructionTurnover.id)):
        rows.append(("turnover", row.state, row.evidence))
    for row in session.scalars(select(ConstructionRegime).order_by(ConstructionRegime.id)):
        rows.append(("regime", row.state, row.evidence))
    for row in session.scalars(select(ConstructionTail).order_by(ConstructionTail.id)):
        rows.append(("tail", row.state, row.evidence))
    for row in session.scalars(select(ConstructionStability).order_by(ConstructionStability.id)):
        rows.append(("stability", row.state, row.evidence))
    for row in session.scalars(select(ConstructionCertification).order_by(ConstructionCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def allocation_monitoring(session: Session) -> list[tuple[str, str, str]]:
    """Stored allocation-monitoring rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(AdaptiveContract).order_by(AdaptiveContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveDegradation).order_by(AdaptiveDegradation.id)):
        rows.append(("degradation", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveAllocation).order_by(AdaptiveAllocation.id)):
        rows.append(("allocation", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveCorrelation).order_by(AdaptiveCorrelation.id)):
        rows.append(("correlation", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveLiquidity).order_by(AdaptiveLiquidity.id)):
        rows.append(("liquidity", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveSignal).order_by(AdaptiveSignal.id)):
        rows.append(("signal", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveAttribution).order_by(AdaptiveAttribution.id)):
        rows.append(("attribution", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveChange).order_by(AdaptiveChange.id)):
        rows.append(("change", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveRestriction).order_by(AdaptiveRestriction.id)):
        rows.append(("restriction", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveReallocation).order_by(AdaptiveReallocation.id)):
        rows.append(("reallocation", row.state, row.evidence))
    for row in session.scalars(select(AdaptiveCertification).order_by(AdaptiveCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def research_lifecycle(session: Session) -> list[tuple[str, str, str]]:
    """Stored research-lifecycle rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(ResearchCycleContract).order_by(ResearchCycleContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleHypothesis).order_by(ResearchCycleHypothesis.id)):
        rows.append(("hypothesis", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleExperiment).order_by(ResearchCycleExperiment.id)):
        rows.append(("experiment", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleRevision).order_by(ResearchCycleRevision.id)):
        rows.append(("revision", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleStatistic).order_by(ResearchCycleStatistic.id)):
        rows.append(("statistics", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleExecution).order_by(ResearchCycleExecution.id)):
        rows.append(("execution", row.state, row.evidence))
    for row in session.scalars(select(ResearchCyclePortfolio).order_by(ResearchCyclePortfolio.id)):
        rows.append(("portfolio", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleReview).order_by(ResearchCycleReview.id)):
        rows.append(("review", row.state, row.evidence))
    for row in session.scalars(select(ResearchCyclePromotion).order_by(ResearchCyclePromotion.id)):
        rows.append(("promotion", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleObservation).order_by(ResearchCycleObservation.id)):
        rows.append(("observation", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleRetirement).order_by(ResearchCycleRetirement.id)):
        rows.append(("retirement", row.state, row.evidence))
    for row in session.scalars(select(ResearchCycleCertification).order_by(ResearchCycleCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def integration(session: Session) -> list[tuple[str, str, str]]:
    """Stored integration rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(IntegrationContract).order_by(IntegrationContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(IntegrationLineage).order_by(IntegrationLineage.id)):
        rows.append(("lineage", row.state, row.evidence))
    for row in session.scalars(select(IntegrationConsistency).order_by(IntegrationConsistency.id)):
        rows.append(("consistency", row.state, row.evidence))
    for row in session.scalars(select(IntegrationLedger).order_by(IntegrationLedger.id)):
        rows.append(("ledger", row.state, row.evidence))
    for row in session.scalars(select(IntegrationReplay).order_by(IntegrationReplay.id)):
        rows.append(("replay", row.state, row.evidence))
    for row in session.scalars(select(IntegrationIdempotency).order_by(IntegrationIdempotency.id)):
        rows.append(("idempotency", row.state, row.evidence))
    for row in session.scalars(select(IntegrationRecovery).order_by(IntegrationRecovery.id)):
        rows.append(("recovery", row.state, row.evidence))
    for row in session.scalars(select(IntegrationGovernance).order_by(IntegrationGovernance.id)):
        rows.append(("governance", row.state, row.evidence))
    for row in session.scalars(select(IntegrationInvalidation).order_by(IntegrationInvalidation.id)):
        rows.append(("invalidation", row.state, row.evidence))
    for row in session.scalars(select(IntegrationObservability).order_by(IntegrationObservability.id)):
        rows.append(("operations", row.state, row.evidence))
    for row in session.scalars(select(IntegrationRelease).order_by(IntegrationRelease.id)):
        rows.append(("release", row.state, row.evidence))
    for row in session.scalars(select(IntegrationCertification).order_by(IntegrationCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def service_reliability(session: Session) -> list[tuple[str, str, str]]:
    """Stored operational-reliability rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(ReliabilityContract).order_by(ReliabilityContract.id)):
        rows.append(("contract", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityIngestion).order_by(ReliabilityIngestion.id)):
        rows.append(("ingestion", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityWorker).order_by(ReliabilityWorker.id)):
        rows.append(("workers", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityContinuity).order_by(ReliabilityContinuity.id)):
        rows.append(("continuity", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityCapacity).order_by(ReliabilityCapacity.id)):
        rows.append(("capacity", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityEndurance).order_by(ReliabilityEndurance.id)):
        rows.append(("endurance", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityRecovery).order_by(ReliabilityRecovery.id)):
        rows.append(("recovery", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityIncident).order_by(ReliabilityIncident.id)):
        rows.append(("incidents", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityRunbook).order_by(ReliabilityRunbook.id)):
        rows.append(("runbooks", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityRelease).order_by(ReliabilityRelease.id)):
        rows.append(("release", row.state, row.evidence))
    for row in session.scalars(select(ReliabilityCertification).order_by(ReliabilityCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def security_acceptance(session: Session) -> list[tuple[str, str, str]]:
    """Stored security-acceptance rows through the certification reading."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(AcceptanceThreat).order_by(AcceptanceThreat.id)):
        rows.append(("threat", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceIdentity).order_by(AcceptanceIdentity.id)):
        rows.append(("identity", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceAgent).order_by(AcceptanceAgent.id)):
        rows.append(("agents", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceRisk).order_by(AcceptanceRisk.id)):
        rows.append(("risk", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceEvidence).order_by(AcceptanceEvidence.id)):
        rows.append(("evidence", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceApplication).order_by(AcceptanceApplication.id)):
        rows.append(("application", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceSupply).order_by(AcceptanceSupply.id)):
        rows.append(("supply", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceBoundary).order_by(AcceptanceBoundary.id)):
        rows.append(("boundary", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceMonitoring).order_by(AcceptanceMonitoring.id)):
        rows.append(("monitoring", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceAdversarial).order_by(AcceptanceAdversarial.id)):
        rows.append(("adversarial", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceRemediation).order_by(AcceptanceRemediation.id)):
        rows.append(("remediation", row.state, row.evidence))
    for row in session.scalars(select(AcceptanceCertification).order_by(AcceptanceCertification.id)):
        rows.append(("certification", row.state, row.evidence))
    return rows


def release_candidate(session: Session) -> list[tuple[str, str, str]]:
    """Stored release-candidate rows through the decision."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(PlatformRequirement).order_by(PlatformRequirement.id)):
        rows.append(("requirements", row.state, row.evidence))
    for row in session.scalars(select(PlatformCandidate).order_by(PlatformCandidate.id)):
        rows.append(("candidate", row.state, row.evidence))
    for row in session.scalars(select(PlatformData).order_by(PlatformData.id)):
        rows.append(("data", row.state, row.evidence))
    for row in session.scalars(select(PlatformResearch).order_by(PlatformResearch.id)):
        rows.append(("research", row.state, row.evidence))
    for row in session.scalars(select(PlatformRisk).order_by(PlatformRisk.id)):
        rows.append(("risk", row.state, row.evidence))
    for row in session.scalars(select(PlatformGovernance).order_by(PlatformGovernance.id)):
        rows.append(("governance", row.state, row.evidence))
    for row in session.scalars(select(PlatformIntegration).order_by(PlatformIntegration.id)):
        rows.append(("integration", row.state, row.evidence))
    for row in session.scalars(select(PlatformReliability).order_by(PlatformReliability.id)):
        rows.append(("reliability", row.state, row.evidence))
    for row in session.scalars(select(PlatformSecurity).order_by(PlatformSecurity.id)):
        rows.append(("security", row.state, row.evidence))
    for row in session.scalars(select(PlatformDefect).order_by(PlatformDefect.id)):
        rows.append(("defects", row.state, row.evidence))
    for row in session.scalars(select(PlatformEvidence).order_by(PlatformEvidence.id)):
        rows.append(("evidence", row.state, row.evidence))
    for row in session.scalars(select(PlatformHandover).order_by(PlatformHandover.id)):
        rows.append(("handover", row.state, row.evidence))
    for row in session.scalars(select(PlatformDecision).order_by(PlatformDecision.id)):
        rows.append(("decision", row.state, row.evidence))
    return rows


def project_closure(session: Session) -> list[tuple[str, str, str]]:
    """Stored project-closure rows through the decision."""
    rows: list[tuple[str, str, str]] = []
    for row in session.scalars(select(ClosureReconciliation).order_by(ClosureReconciliation.id)):
        rows.append(("reconciliation", row.state, row.evidence))
    for row in session.scalars(select(ClosureArchitecture).order_by(ClosureArchitecture.id)):
        rows.append(("architecture", row.state, row.evidence))
    for row in session.scalars(select(ClosureResearch).order_by(ClosureResearch.id)):
        rows.append(("research", row.state, row.evidence))
    for row in session.scalars(select(ClosureRisk).order_by(ClosureRisk.id)):
        rows.append(("risk", row.state, row.evidence))
    for row in session.scalars(select(ClosureGovernance).order_by(ClosureGovernance.id)):
        rows.append(("governance", row.state, row.evidence))
    for row in session.scalars(select(ClosureSecurity).order_by(ClosureSecurity.id)):
        rows.append(("security", row.state, row.evidence))
    for row in session.scalars(select(ClosureReliability).order_by(ClosureReliability.id)):
        rows.append(("reliability", row.state, row.evidence))
    for row in session.scalars(select(ClosureRelease).order_by(ClosureRelease.id)):
        rows.append(("release", row.state, row.evidence))
    for row in session.scalars(select(ClosureRunbook).order_by(ClosureRunbook.id)):
        rows.append(("runbooks", row.state, row.evidence))
    for row in session.scalars(select(ClosureOwnership).order_by(ClosureOwnership.id)):
        rows.append(("ownership", row.state, row.evidence))
    for row in session.scalars(select(ClosureResidual).order_by(ClosureResidual.id)):
        rows.append(("residual", row.state, row.evidence))
    for row in session.scalars(select(ClosureRehearsal).order_by(ClosureRehearsal.id)):
        rows.append(("rehearsal", row.state, row.evidence))
    for row in session.scalars(select(ClosureDecision).order_by(ClosureDecision.id)):
        rows.append(("decision", row.state, row.evidence))
    return rows


def trials(session: Session, run_id: int) -> list[BacktestOptimizationTrial]:
    return list(
        session.scalars(
            select(BacktestOptimizationTrial).where(BacktestOptimizationTrial.run_id == run_id).order_by(BacktestOptimizationTrial.trial_index)
        ).all()
    )
