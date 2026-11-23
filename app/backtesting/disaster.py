"""Record disaster-recovery readings. A missing backup stays unverified."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Integer, column, func, literal, select, table
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.backtesting.lifecycle import reactivate
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob
from app.database.models.btbs import (
    RecoveryBackup,
    RecoveryIngestion,
    CertificationResult,
    RecoveryGovernance,
    RecoveryLedger,
    RecoveryContinuity,
    RecoveryDrill,
    RecoveryObservation,
    RecoveryPlan,
    RecoverySecurity,
    RecoveryVerification,
    RecoveryRequirement,
    RecoveryResearch,
    ResearchCampaign,
    TelemetryContract,
    TelemetryTrace,
)
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount, PaperEntry, PaperFill, PaperOrder
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy, StrategySignal, StrategyVersion

REQUIREMENTS_VERSION = "m27-requirements-v1"
BACKUP_VERSION = "m27-backup-v1"
INGESTION_VERSION = "m27-chain-v1"
RESEARCH_VERSION = "m27-research-v1"
LEDGER_VERSION = "m27-ledger-v1"
GOVERNANCE_VERSION = "m27-governance-v1"
PLAN_VERSION = "m27-orchestration-v1"
VERIFICATION_VERSION = "m27-verification-v1"
DRILL_VERSION = "m27-drill-v1"
CONTINUITY_VERSION = "m27-continuity-v1"
OBSERVATION_VERSION = "m27-observability-v1"
SECURITY_VERSION = "m27-security-v1"
JOB_ID = 109


def _operator(operator: str) -> str:
    if not operator.strip():
        raise ConfigError("operator")
    return operator.strip()


def _guard(session: Session) -> tuple[tuple[tuple[int, str], ...], int]:
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0 or any(status == "VALIDATED" for _, status in before):
        raise ConfigError("recovery")
    return before, accounts


def _unchanged(session: Session, before: tuple[tuple[int, str], ...]) -> None:
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != before or accounts != 0:
        raise ConfigError("recovery")


def _gap(session: Session) -> tuple[int, int, int]:
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    if len(gaps) != 1:
        raise ConfigError("gap")
    after_block, missing = gaps[0]
    return len(blocks), after_block, missing


def record_requirements(session: Session, operator: str, recorded_at: datetime) -> RecoveryRequirement:
    """Store unknown. Recovery objectives stay empty."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryRequirement).where(RecoveryRequirement.rule_version == REQUIREMENTS_VERSION))
    if existing is not None:
        return existing
    before, _accounts = _guard(session)
    count, after_block, missing = _gap(session)
    row = RecoveryRequirement(
        rule_version=REQUIREMENTS_VERSION,
        state="unknown",
        block_count=count,
        gap_after_block=after_block,
        gap_blocks=missing,
        paper_accounts=0,
        rpo=None,
        rto=None,
        evidence=(
            f"stored blocks {count}; gap of {missing} blocks after {after_block} is not in this database; "
            "paper accounts 0; recovery point empty; recovery time empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    _unchanged(session, before)
    return row


def record_backup(session: Session, operator: str, recorded_at: datetime) -> RecoveryBackup:
    """Store unverified. No dump is taken and no restore is run."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryBackup).where(RecoveryBackup.rule_version == BACKUP_VERSION))
    if existing is not None:
        return existing
    requirements = record_requirements(session, operator, recorded_at)
    mode = session.scalar(select(func.current_setting(literal("archive_mode"))))
    checksums = session.scalar(select(func.current_setting(literal("data_checksums"))))
    archiver = table("pg_stat_archiver", column("archived_count", Integer))
    archived = session.scalar(select(archiver.c.archived_count))
    if (
        requirements.state != "unknown"
        or mode != "off"
        or checksums != "off"
        or archived != 0
    ):
        raise ConfigError("backup")
    row = RecoveryBackup(
        rule_version=BACKUP_VERSION,
        state="unverified",
        manifests=0,
        archived_wal=0,
        archive_mode="off",
        data_checksums=False,
        evidence="manifests 0; archived WAL files 0; archive mode off; data checksums off; no dump was taken",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_ingestion(session: Session, operator: str, recorded_at: datetime) -> RecoveryIngestion:
    """Store FAIL. The measured gap stays absent and rewind is not run."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryIngestion).where(RecoveryIngestion.rule_version == INGESTION_VERSION))
    if existing is not None:
        return existing
    backup = record_backup(session, operator, recorded_at)
    _count, after_block, missing = _gap(session)
    unsupported = int(session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    if backup.state != "unverified" or unsupported != 0 or job is None or job.status != "paused":
        raise ConfigError("ingestion")
    row = RecoveryIngestion(
        rule_version=INGESTION_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        spec_494_blocks=0,
        rewind_run=False,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=(
            f"gap of {missing} blocks after {after_block} stays absent; "
            f"job {JOB_ID} stays paused at cursor {cursor}; rewind was not run"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    if again is None or str(again.cursor) != cursor or again.status != "paused":
        raise ConfigError("job")
    return row


def record_reconstruction(session: Session, operator: str, recorded_at: datetime) -> RecoveryResearch:
    """Store NOT_EVALUATED. Placeholder code hashes are not replayed."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryResearch).where(RecoveryResearch.rule_version == RESEARCH_VERSION))
    if existing is not None:
        return existing
    ingestion = record_ingestion(session, operator, recorded_at)
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    signals = int(session.scalar(select(func.count()).select_from(StrategySignal)) or 0)
    validated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "VALIDATED")
        )
        or 0
    )
    campaigns = int(session.scalar(select(func.count()).select_from(ResearchCampaign)) or 0)
    if ingestion.state != "FAIL" or not hashes or any(code_hash != "0" for code_hash in hashes) or validated != 0 or campaigns != 0:
        raise ConfigError("research")
    row = RecoveryResearch(
        rule_version=RESEARCH_VERSION,
        state="NOT_EVALUATED",
        code_hash_status="unverifiable",
        signals=signals,
        validated_signals=0,
        campaigns=0,
        reconstructed=False,
        evidence=(
            f"code hashes {len(hashes)} are unverifiable; signals {signals}; validated signals 0; "
            "campaigns 0; no historical input was replaced"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def record_ledger(session: Session, operator: str, recorded_at: datetime) -> RecoveryLedger:
    """Store NOT_EVALUATED. An empty journal is not adjusted."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryLedger).where(RecoveryLedger.rule_version == LEDGER_VERSION))
    if existing is not None:
        return existing
    research = record_reconstruction(session, operator, recorded_at)
    accounts = _count(session, PaperAccount)
    entries = _count(session, PaperEntry)
    fills = _count(session, PaperFill)
    orders = _count(session, PaperOrder)
    decisions = _count(session, RiskDecision)
    executions = _count(session, ExecutionOrder)
    if research.state != "NOT_EVALUATED" or any(value != 0 for value in (accounts, entries, fills, orders, decisions, executions)):
        raise ConfigError("ledger")
    row = RecoveryLedger(
        rule_version=LEDGER_VERSION,
        state="NOT_EVALUATED",
        paper_accounts=0,
        paper_entries=0,
        paper_fills=0,
        paper_orders=0,
        risk_decisions=0,
        balance_adjusted=False,
        evidence="paper accounts 0; entries 0; fills 0; orders 0; risk decisions 0; no balance was adjusted",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_authority(session: Session, operator: str, recorded_at: datetime) -> RecoveryGovernance:
    """Store not_authorized. Reactivation stays refused."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryGovernance).where(RecoveryGovernance.rule_version == GOVERNANCE_VERSION))
    if existing is not None:
        return existing
    ledger = record_ledger(session, operator, recorded_at)
    present = session.scalar(select(func.to_regclass(literal("btbs.governance_versions"))))
    certifications = _count(session, CertificationResult)
    if ledger.state != "NOT_EVALUATED" or present is not None or certifications != 0:
        raise ConfigError("governance")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        if "approval" not in str(exc):
            raise
    else:
        raise ConfigError("governance")
    row = RecoveryGovernance(
        rule_version=GOVERNANCE_VERSION,
        state="not_authorized",
        authority_revived=False,
        certifications=0,
        governance_present=False,
        evidence="governance versions absent; certifications 0; reactivation requires approval; no authority was revived",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_plan(session: Session, operator: str, recorded_at: datetime) -> RecoveryPlan:
    """Store not_authorized. The plan text does not execute a stage."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryPlan).where(RecoveryPlan.rule_version == PLAN_VERSION))
    if existing is not None:
        return existing
    authority = record_authority(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    if authority.state != "not_authorized" or job is None or job.status != "paused":
        raise ConfigError("plan")
    row = RecoveryPlan(
        rule_version=PLAN_VERSION,
        state="not_authorized",
        stage_executed=False,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=f"plan text only; no stage was executed; job {JOB_ID} stays paused at cursor {cursor}",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    if again is None or str(again.cursor) != cursor or again.status != "paused":
        raise ConfigError("job")
    return row


def record_verification(session: Session, operator: str, recorded_at: datetime) -> RecoveryVerification:
    """Store NOT_EVALUATED. The gap and the absent backup block certification."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryVerification).where(RecoveryVerification.rule_version == VERIFICATION_VERSION))
    if existing is not None:
        return existing
    plan = record_plan(session, operator, recorded_at)
    backup = session.scalar(select(RecoveryBackup).where(RecoveryBackup.rule_version == BACKUP_VERSION))
    ingestion = session.scalar(select(RecoveryIngestion).where(RecoveryIngestion.rule_version == INGESTION_VERSION))
    if plan.state != "not_authorized" or backup is None or backup.state != "unverified" or ingestion is None or ingestion.state != "FAIL":
        raise ConfigError("verification")
    row = RecoveryVerification(
        rule_version=VERIFICATION_VERSION,
        state="NOT_EVALUATED",
        certified=False,
        backup_state="unverified",
        ingestion_state="FAIL",
        evidence=(
            f"backup unverified; ingestion FAIL on a gap of {ingestion.gap_blocks} blocks "
            f"after {ingestion.gap_after_block}; certification stays false"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_drill(session: Session, operator: str, recorded_at: datetime) -> RecoveryDrill:
    """Store not_run. No database is dropped and no fault is injected."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryDrill).where(RecoveryDrill.rule_version == DRILL_VERSION))
    if existing is not None:
        return existing
    verification = record_verification(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    checkpoints = _count(session, CollectionCheckpoint)
    if verification.state != "NOT_EVALUATED" or job is None or job.status != "paused" or checkpoints == 0:
        raise ConfigError("drill")
    after = _count(session, CollectionCheckpoint)
    again = session.get(CollectionJob, JOB_ID)
    if after != checkpoints or again is None or str(again.cursor) != cursor or again.status != "paused":
        raise ConfigError("drill")
    row = RecoveryDrill(
        rule_version=DRILL_VERSION,
        state="not_run",
        drill_executed=False,
        fault_injected=False,
        worker_stopped=False,
        checkpoint_count=checkpoints,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=(
            f"checkpoints {checkpoints}; job {JOB_ID} stays paused at cursor {cursor}; "
            "no drill was executed; no fault was injected"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _count(session, CollectionCheckpoint) != checkpoints:
        raise ConfigError("checkpoint")
    return row


def record_continuity(session: Session, operator: str, recorded_at: datetime) -> RecoveryContinuity:
    """Store not_authorized. No service is resumed."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryContinuity).where(RecoveryContinuity.rule_version == CONTINUITY_VERSION))
    if existing is not None:
        return existing
    drill = record_drill(session, operator, recorded_at)
    if drill.state != "not_run":
        raise ConfigError("continuity")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        if "approval" not in str(exc):
            raise
    else:
        raise ConfigError("continuity")
    row = RecoveryContinuity(
        rule_version=CONTINUITY_VERSION,
        state="not_authorized",
        resumed=False,
        evidence="no service was resumed; reactivation requires approval",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_recovery_observability(session: Session, operator: str, recorded_at: datetime) -> RecoveryObservation:
    """Store unknown. Missing telemetry is not a successful restore."""
    name = _operator(operator)
    existing = session.scalar(select(RecoveryObservation).where(RecoveryObservation.rule_version == OBSERVATION_VERSION))
    if existing is not None:
        return existing
    continuity = record_continuity(session, operator, recorded_at)
    telemetry = _count(session, TelemetryContract)
    traces = _count(session, TelemetryTrace)
    if continuity.state != "not_authorized" or telemetry != 0 or traces != 0:
        raise ConfigError("observability")
    row = RecoveryObservation(
        rule_version=OBSERVATION_VERSION,
        state="unknown",
        telemetry_rows=0,
        trace_ids=0,
        rpo=None,
        rto=None,
        evidence="telemetry rows 0; trace ids 0; recovery point empty; recovery time empty; missing telemetry is not a successful restore",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_recovery_security(session: Session, operator: str, recorded_at: datetime) -> RecoverySecurity:
    """Store refused. A clear signing scan does not grant a restore right."""
    name = _operator(operator)
    existing = session.scalar(select(RecoverySecurity).where(RecoverySecurity.rule_version == SECURITY_VERSION))
    if existing is not None:
        return existing
    observation = record_recovery_observability(session, operator, recorded_at)
    offenders = signing_offenders()
    if observation.state != "unknown" or offenders:
        raise ConfigError("security")
    row = RecoverySecurity(
        rule_version=SECURITY_VERSION,
        state="refused",
        restore_granted=False,
        isolation_clear=True,
        evidence="signing scan clear; no restore right was granted; no credential is stored",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("evidence")
    session.add(row)
    session.flush()
    return row
