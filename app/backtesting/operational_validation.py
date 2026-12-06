"""Record integration readings. An empty ledger is not an idempotency proof. Missing telemetry is not healthy."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.core.errors import ConfigError
from app.database.models import Block, DataQualityIssue, LiquidityEstimate, OperationalIncident, TradingFeature
from app.database.models.btbs import (
    AdaptiveCertification,
    ConstructionCertification,
    DataCertification,
    IntegrationAssurance,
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
    IntegrationStress,
    PortfolioVersion,
    RecoveryBackup,
    ResearchApproval,
    ResearchCycleCertification,
    ResearchDataset,
    SimulationCertification,
)
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount, PaperEntry, PaperOrder
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy, StrategySignal

CONTRACT_VERSION = "m36-contract-v1"
LINEAGE_VERSION = "m36-lineage-v1"
CONSISTENCY_VERSION = "m36-consistency-v1"
LEDGER_VERSION = "m36-ledger-v1"
REPLAY_VERSION = "m36-replay-v1"
IDEMPOTENCY_VERSION = "m36-idempotency-v1"
RECOVERY_VERSION = "m36-recovery-v1"
GOVERNANCE_VERSION = "m36-governance-v1"
INVALIDATION_VERSION = "m36-invalidation-v1"
OPERATIONS_VERSION = "m36-operations-v1"
RELEASE_VERSION = "m36-release-v1"
CERTIFICATION_VERSION = "m36-certification-v1"
STRESS_VERSION = "m36-stress-v1"
ASSURANCE_VERSION = "m36-assurance-v1"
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
        raise ConfigError("integration")


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _evidence(text: str) -> str:
    if "://" in text or "CERTIFIED" in text:
        raise ConfigError("evidence")
    return text


def _gap(session: Session) -> tuple[int, int]:
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    if len(gaps) != 1:
        raise ConfigError("gap")
    return gaps[0]


def _setting(session: Session, name: str) -> str:
    value = session.scalar(select(func.current_setting(literal(name))))
    return "" if value is None else str(value)


def _certified(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model).where(model.certified.is_(True))) or 0)


def record_integration_contract(session: Session, operator: str, recorded_at: datetime) -> IntegrationContract:
    """Store uncontracted. No shared version, trace, or fingerprint is written."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationContract).where(IntegrationContract.rule_version == CONTRACT_VERSION)
    )
    if existing is not None:
        return existing
    _guard(session)
    row = IntegrationContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        contract_version=None,
        trace_id=None,
        fingerprint=None,
        evidence=_evidence("scope is the research database; no contract version, trace, or fingerprint is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_lineage_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationLineage:
    """Store FAIL. The measured hole stays visible and the dataset stays uncertified."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationLineage).where(IntegrationLineage.rule_version == LINEAGE_VERSION))
    if existing is not None:
        return existing
    contract = record_integration_contract(session, operator, recorded_at)
    after_block, missing = _gap(session)
    features = _count(session, TradingFeature)
    certified = _certified(session, DataCertification)
    rows = _count(session, DataCertification)
    if contract.state != "uncontracted" or missing <= 0 or features != 0 or certified != 0 or rows != 0:
        raise ConfigError("lineage")
    row = IntegrationLineage(
        rule_version=LINEAGE_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        dataset_certified=False,
        feature_rows=0,
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; dataset certified false; feature rows 0"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_state_consistency(session: Session, operator: str, recorded_at: datetime) -> IntegrationConsistency:
    """Store NOT_EVALUATED. Signals, risk, paper, and execution stay unjoined."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationConsistency).where(IntegrationConsistency.rule_version == CONSISTENCY_VERSION)
    )
    if existing is not None:
        return existing
    lineage = record_lineage_reading(session, operator, recorded_at)
    signals = _count(session, StrategySignal)
    unvalidated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "UNVALIDATED")
        )
        or 0
    )
    decisions = _count(session, RiskDecision)
    orders = _count(session, PaperOrder)
    execution_orders = _count(session, ExecutionOrder)
    if (
        lineage.state != "FAIL"
        or lineage.dataset_certified
        or signals <= 0
        or unvalidated != signals
        or decisions != 0
        or orders != 0
        or execution_orders != 0
    ):
        raise ConfigError("consistency")
    row = IntegrationConsistency(
        rule_version=CONSISTENCY_VERSION,
        state="NOT_EVALUATED",
        signal_rows=signals,
        unvalidated_signals=unvalidated,
        risk_decisions=0,
        paper_orders=0,
        execution_orders=0,
        evidence=_evidence(
            f"unvalidated signals {signals}; risk decisions 0; paper orders 0; execution orders 0"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_ledger_reconciliation(session: Session, operator: str, recorded_at: datetime) -> IntegrationLedger:
    """Store INSUFFICIENT_DATA. No balance is invented."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationLedger).where(IntegrationLedger.rule_version == LEDGER_VERSION))
    if existing is not None:
        return existing
    consistency = record_state_consistency(session, operator, recorded_at)
    entries = _count(session, PaperEntry)
    books = _count(session, PortfolioVersion)
    if consistency.state != "NOT_EVALUATED" or consistency.paper_orders != 0 or entries != 0 or books != 0:
        raise ConfigError("ledger")
    row = IntegrationLedger(
        rule_version=LEDGER_VERSION,
        state="INSUFFICIENT_DATA",
        paper_entries=0,
        portfolio_books=0,
        reconciled_balance_rao=None,
        evidence=_evidence("paper entries 0; portfolio books 0; reconciled balance empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_replay_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationReplay:
    """Store FAIL. No replay is executed."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationReplay).where(IntegrationReplay.rule_version == REPLAY_VERSION))
    if existing is not None:
        return existing
    ledger = record_ledger_reconciliation(session, operator, recorded_at)
    after_block, missing = _gap(session)
    datasets = _count(session, ResearchDataset)
    if ledger.state != "INSUFFICIENT_DATA" or ledger.reconciled_balance_rao is not None or missing <= 0 or datasets != 0:
        raise ConfigError("replay")
    row = IntegrationReplay(
        rule_version=REPLAY_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        dataset_rows=0,
        seed=None,
        evidence=_evidence(f"gap of {missing} blocks after {after_block}; datasets 0; seed empty; no replay was run"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_idempotency_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationIdempotency:
    """Store NOT_EVALUATED. An empty ledger is not an idempotency proof."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationIdempotency).where(IntegrationIdempotency.rule_version == IDEMPOTENCY_VERSION)
    )
    if existing is not None:
        return existing
    replay = record_replay_reading(session, operator, recorded_at)
    entries = _count(session, PaperEntry)
    if replay.state != "FAIL" or entries != 0:
        raise ConfigError("idempotency")
    row = IntegrationIdempotency(
        rule_version=IDEMPOTENCY_VERSION,
        state="NOT_EVALUATED",
        paper_entries=0,
        duplicate_attempts=0,
        evidence=_evidence("paper entries 0; duplicate attempts 0; an empty ledger is not an idempotency proof"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_recovery_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationRecovery:
    """Store NOT_EVALUATED. Archive and checksums stay off and no restore is run."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationRecovery).where(IntegrationRecovery.rule_version == RECOVERY_VERSION))
    if existing is not None:
        return existing
    idempotency = record_idempotency_reading(session, operator, recorded_at)
    backups = _count(session, RecoveryBackup)
    archive = _setting(session, "archive_mode")
    checksums = _setting(session, "data_checksums")
    if idempotency.state != "NOT_EVALUATED" or backups != 0 or archive != "off" or checksums != "off":
        raise ConfigError("recovery")
    row = IntegrationRecovery(
        rule_version=RECOVERY_VERSION,
        state="NOT_EVALUATED",
        backup_rows=0,
        archive_mode="off",
        data_checksums="off",
        recovery_seconds=None,
        evidence=_evidence("backup rows 0; archive mode off; data checksums off; recovery seconds empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_governance_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationGovernance:
    """Store not_authorized. No agent contract and no approval are stored."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationGovernance).where(IntegrationGovernance.rule_version == GOVERNANCE_VERSION)
    )
    if existing is not None:
        return existing
    recovery = record_recovery_reading(session, operator, recorded_at)
    contracts = 0  # agent_contracts is retired; the table is not a live dependency
    approvals = _count(session, ResearchApproval)
    if recovery.state != "NOT_EVALUATED" or contracts != 0 or approvals != 0:
        raise ConfigError("governance")
    row = IntegrationGovernance(
        rule_version=GOVERNANCE_VERSION,
        state="not_authorized",
        agent_contracts=0,
        approvals=0,
        self_certified=False,
        evidence=_evidence("agent contracts 0; approvals 0; self certified false; no tool was granted"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_invalidation_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationInvalidation:
    """Store not_authorized. Certificate tables stay empty and no row is deleted."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationInvalidation).where(IntegrationInvalidation.rule_version == INVALIDATION_VERSION)
    )
    if existing is not None:
        return existing
    governance = record_governance_reading(session, operator, recorded_at)
    counts = (
        _count(session, DataCertification),
        _count(session, SimulationCertification),
        _count(session, ConstructionCertification),
        _count(session, AdaptiveCertification),
        _count(session, ResearchCycleCertification),
    )
    certified = (
        _certified(session, DataCertification),
        _certified(session, SimulationCertification),
        _certified(session, ConstructionCertification),
        _certified(session, AdaptiveCertification),
        _certified(session, ResearchCycleCertification),
    )
    if governance.state != "not_authorized" or governance.self_certified or any(counts) or any(certified):
        raise ConfigError("invalidation")
    row = IntegrationInvalidation(
        rule_version=INVALIDATION_VERSION,
        state="not_authorized",
        data_certifications=0,
        simulation_certifications=0,
        construction_certifications=0,
        monitoring_certifications=0,
        lifecycle_certifications=0,
        rows_deleted=0,
        evidence=_evidence("five certificate tables are 0; rows deleted 0; no historical row was rewritten"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_operations_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationObservability:
    """Store unknown. Missing telemetry is not healthy."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationObservability).where(IntegrationObservability.rule_version == OPERATIONS_VERSION)
    )
    if existing is not None:
        return existing
    invalidation = record_invalidation_reading(session, operator, recorded_at)
    incidents = _count(session, OperationalIncident)
    if invalidation.state != "not_authorized" or invalidation.rows_deleted != 0 or incidents != 0:
        raise ConfigError("operations")
    row = IntegrationObservability(
        rule_version=OPERATIONS_VERSION,
        state="unknown",
        incident_rows=0,
        evidence=_evidence("operational incidents 0; missing telemetry is not healthy"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_reading(session: Session, operator: str, recorded_at: datetime) -> IntegrationRelease:
    """Store not_authorized. Governance stays absent and nothing is deployed."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationRelease).where(IntegrationRelease.rule_version == RELEASE_VERSION))
    if existing is not None:
        return existing
    operations = record_operations_reading(session, operator, recorded_at)
    governance = session.scalar(select(func.to_regclass(literal("btbs.governance_versions"))))
    if operations.state != "unknown" or governance is not None:
        raise ConfigError("release")
    row = IntegrationRelease(
        rule_version=RELEASE_VERSION,
        state="not_authorized",
        governance_present=False,
        evidence=_evidence("governance absent; nothing was deployed"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_operations_certificate(session: Session, operator: str, recorded_at: datetime) -> IntegrationCertification:
    """Store not_authorized. A failed lineage and an empty ledger are not an operations certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(IntegrationCertification).where(IntegrationCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    release = record_release_reading(session, operator, recorded_at)
    lineage = session.scalar(select(IntegrationLineage).where(IntegrationLineage.rule_version == LINEAGE_VERSION))
    replay = session.scalar(select(IntegrationReplay).where(IntegrationReplay.rule_version == REPLAY_VERSION))
    ledger = session.scalar(select(IntegrationLedger).where(IntegrationLedger.rule_version == LEDGER_VERSION))
    if (
        release.state != "not_authorized"
        or release.governance_present
        or lineage is None
        or replay is None
        or ledger is None
        or lineage.state != "FAIL"
        or replay.state != "FAIL"
        or ledger.state != "INSUFFICIENT_DATA"
    ):
        raise ConfigError("certification")
    row = IntegrationCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "lineage is FAIL; replay is FAIL; ledger is INSUFFICIENT_DATA; reviewers 0; certified false; "
            "this reading does not certify operations"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_integration_stress(session: Session, operator: str, recorded_at: datetime) -> IntegrationStress:
    """Store not_run. A clear signing scan does not change a quote or a certificate."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationStress).where(IntegrationStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    certification = record_operations_certificate(session, operator, recorded_at)
    before_quotes = _count(session, LiquidityEstimate)
    before_issues = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    offenders = signing_offenders()
    if certification.state != "not_authorized" or certification.certified or before_quotes <= 0 or before_issues <= 0 or offenders:
        raise ConfigError("stress")
    row = IntegrationStress(
        rule_version=STRESS_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        rows_changed=0,
        evidence=_evidence("signing scan clear; no row was changed; a clear scan is not an integration stress test"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after_quotes = _count(session, LiquidityEstimate)
    after_issues = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    if after_quotes != before_quotes or after_issues != before_issues:
        raise ConfigError("stress")
    return row


def record_operations_assurance(session: Session, operator: str, recorded_at: datetime) -> IntegrationAssurance:
    """Store not_authorized. Operations are not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(IntegrationAssurance).where(IntegrationAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    stress = record_integration_stress(session, operator, recorded_at)
    if stress.state != "not_run" or stress.injection_run or stress.rows_changed != 0:
        raise ConfigError("assurance")
    row = IntegrationAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify operations "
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
