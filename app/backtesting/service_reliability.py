"""Record service-reliability readings. Alert constants are not an approved objective. A stale sample is not a recovery time."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.config.loader import project_root
from app.core.errors import ConfigError
from app.database.models import (
    Block,
    CollectionJob,
    OperationalIncident,
    SystemHealth,
    TradingFeature,
)
from app.database.models.btbs import (
    PortfolioVersion,
    RecoveryBackup,
    ReliabilityAssurance,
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
    ReliabilityStress,
    ReliabilityWorker,
)
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE, LAG_ALERT_BLOCKS

CONTRACT_VERSION = "m37-contract-v1"
INGESTION_VERSION = "m37-ingestion-v1"
WORKERS_VERSION = "m37-workers-v1"
CONTINUITY_VERSION = "m37-continuity-v1"
CAPACITY_VERSION = "m37-capacity-v1"
ENDURANCE_VERSION = "m37-endurance-v1"
RECOVERY_VERSION = "m37-recovery-v1"
INCIDENTS_VERSION = "m37-incidents-v1"
RUNBOOKS_VERSION = "m37-runbooks-v1"
RELEASE_VERSION = "m37-release-v1"
CERTIFICATION_VERSION = "m37-certification-v1"
STRESS_VERSION = "m37-stress-v1"
ASSURANCE_VERSION = "m37-assurance-v1"
SCOPE = "research database"
JOB_ID = 109
HEARTBEAT_SECONDS = 90
STALL_SECONDS = 180
LAG_ALERT = 10
UNIT_ROOTS = (
    Path("/etc/systemd/system"),
    Path("/lib/systemd/system"),
    Path("/usr/lib/systemd/system"),
)
WORKER_MARKERS = (
    "app.workers.live",
    "app.workers.backfill",
    "app.workers.analytics",
    "app.workers.backtest",
    "app.workers.strategies",
)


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
        raise ConfigError("service")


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


def _units() -> int:
    count = 0
    for root in UNIT_ROOTS:
        if root.is_dir():
            count += sum(1 for path in root.glob("btis*") if path.is_file())
    return count


def _workers() -> int:
    running = 0
    proc = Path("/proc")
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if any(marker in command for marker in WORKER_MARKERS):
            running += 1
    return running


def _constants_match() -> bool:
    return (
        int(HEARTBEAT_STALE.total_seconds()) == HEARTBEAT_SECONDS
        and int(CHECKPOINT_STALL.total_seconds()) == STALL_SECONDS
        and LAG_ALERT_BLOCKS == LAG_ALERT
    )


def record_reliability_contract(session: Session, operator: str, recorded_at: datetime) -> ReliabilityContract:
    """Store uncontracted. The alert constants are cited and are not an approved objective."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityContract).where(ReliabilityContract.rule_version == CONTRACT_VERSION)
    )
    if existing is not None:
        return existing
    _guard(session)
    if not _constants_match():
        raise ConfigError("contract")
    row = ReliabilityContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        owner=None,
        slo_objective=None,
        error_budget=None,
        heartbeat_seconds=HEARTBEAT_SECONDS,
        stall_seconds=STALL_SECONDS,
        lag_alert_blocks=LAG_ALERT,
        evidence=_evidence(
            "heartbeat 90; stall 180; lag alert 10; owner empty; objective empty; error budget empty; "
            "these constants are not an approved service objective"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_ingestion_reliability(session: Session, operator: str, recorded_at: datetime) -> ReliabilityIngestion:
    """Store FAIL. The measured hole stays visible and the live sample stays stale."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityIngestion).where(ReliabilityIngestion.rule_version == INGESTION_VERSION)
    )
    if existing is not None:
        return existing
    contract = record_reliability_contract(session, operator, recorded_at)
    after_block, missing = _gap(session)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    sample = session.scalars(
        select(SystemHealth).where(SystemHealth.process == "live").order_by(SystemHealth.sampled_at.desc()).limit(1)
    ).first()
    stale = (
        sample is not None
        and datetime.now(timezone.utc) - sample.sampled_at > HEARTBEAT_STALE
    )
    if (
        contract.state != "uncontracted"
        or contract.slo_objective is not None
        or missing <= 0
        or job is None
        or job.status != "paused"
        or not cursor
        or sample is None
        or not stale
    ):
        raise ConfigError("ingestion")
    row = ReliabilityIngestion(
        rule_version=INGESTION_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        job_id=JOB_ID,
        job_status="paused",
        heartbeat_stale=True,
        live_sampled_at=sample.sampled_at,
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; job {JOB_ID} stays paused; live sample is stale"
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
        raise ConfigError("ingestion")
    return row


def record_worker_reliability(session: Session, operator: str, recorded_at: datetime) -> ReliabilityWorker:
    """Store NOT_EVALUATED. No unit is installed and no worker is started."""
    name = _operator(operator)
    existing = session.scalar(select(ReliabilityWorker).where(ReliabilityWorker.rule_version == WORKERS_VERSION))
    if existing is not None:
        return existing
    ingestion = record_ingestion_reliability(session, operator, recorded_at)
    units = _units()
    workers = _workers()
    features = _count(session, TradingFeature)
    if ingestion.state != "FAIL" or units != 0 or workers != 0 or features != 0:
        raise ConfigError("workers")
    row = ReliabilityWorker(
        rule_version=WORKERS_VERSION,
        state="NOT_EVALUATED",
        installed_units=0,
        running_workers=0,
        feature_rows=0,
        evidence=_evidence("installed units 0; running workers 0; feature rows 0; no worker was started"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_paper_continuity(session: Session, operator: str, recorded_at: datetime) -> ReliabilityContinuity:
    """Store INSUFFICIENT_DATA. No paper action is authorized."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityContinuity).where(ReliabilityContinuity.rule_version == CONTINUITY_VERSION)
    )
    if existing is not None:
        return existing
    workers = record_worker_reliability(session, operator, recorded_at)
    accounts = _count(session, PaperAccount)
    decisions = _count(session, RiskDecision)
    books = _count(session, PortfolioVersion)
    if workers.state != "NOT_EVALUATED" or accounts != 0 or decisions != 0 or books != 0:
        raise ConfigError("continuity")
    row = ReliabilityContinuity(
        rule_version=CONTINUITY_VERSION,
        state="INSUFFICIENT_DATA",
        paper_accounts=0,
        risk_decisions=0,
        portfolio_books=0,
        evidence=_evidence("paper accounts 0; risk decisions 0; portfolio books 0; no action was authorized"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_capacity_reading(session: Session, operator: str, recorded_at: datetime) -> ReliabilityCapacity:
    """Store NOT_EVALUATED. Statement statistics and I/O timing stay off."""
    name = _operator(operator)
    existing = session.scalar(select(ReliabilityCapacity).where(ReliabilityCapacity.rule_version == CAPACITY_VERSION))
    if existing is not None:
        return existing
    continuity = record_paper_continuity(session, operator, recorded_at)
    statements = session.scalar(select(func.to_regclass(literal("pg_stat_statements"))))
    timing = _setting(session, "track_io_timing")
    if continuity.state != "INSUFFICIENT_DATA" or statements is not None or timing != "off":
        raise ConfigError("capacity")
    row = ReliabilityCapacity(
        rule_version=CAPACITY_VERSION,
        state="NOT_EVALUATED",
        statements_present=False,
        io_timing_on=False,
        percentile=None,
        evidence=_evidence("statement statistics absent; io timing off; percentile empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_endurance_reading(session: Session, operator: str, recorded_at: datetime) -> ReliabilityEndurance:
    """Store not_run. No soak is started."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityEndurance).where(ReliabilityEndurance.rule_version == ENDURANCE_VERSION)
    )
    if existing is not None:
        return existing
    capacity = record_capacity_reading(session, operator, recorded_at)
    if capacity.state != "NOT_EVALUATED" or capacity.percentile is not None or _workers() != 0:
        raise ConfigError("endurance")
    row = ReliabilityEndurance(
        rule_version=ENDURANCE_VERSION,
        state="not_run",
        soak_run=False,
        duration_seconds=None,
        evidence=_evidence("soak was not run; duration empty; no worker was placed under load"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_recovery_objectives(session: Session, operator: str, recorded_at: datetime) -> ReliabilityRecovery:
    """Store NOT_EVALUATED. RPO and RTO stay empty and no restore is run."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityRecovery).where(ReliabilityRecovery.rule_version == RECOVERY_VERSION)
    )
    if existing is not None:
        return existing
    endurance = record_endurance_reading(session, operator, recorded_at)
    backups = _count(session, RecoveryBackup)
    archive = _setting(session, "archive_mode")
    checksums = _setting(session, "data_checksums")
    if endurance.state != "not_run" or endurance.soak_run or backups != 0 or archive != "off" or checksums != "off":
        raise ConfigError("recovery")
    row = ReliabilityRecovery(
        rule_version=RECOVERY_VERSION,
        state="NOT_EVALUATED",
        rpo_seconds=None,
        rto_seconds=None,
        backup_rows=0,
        archive_mode="off",
        data_checksums="off",
        evidence=_evidence("rpo empty; rto empty; backup rows 0; archive mode off; data checksums off"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_incident_reading(session: Session, operator: str, recorded_at: datetime) -> ReliabilityIncident:
    """Store unknown. The health check is not called and missing telemetry is not healthy."""
    name = _operator(operator)
    existing = session.scalar(select(ReliabilityIncident).where(ReliabilityIncident.rule_version == INCIDENTS_VERSION))
    if existing is not None:
        return existing
    recovery = record_recovery_objectives(session, operator, recorded_at)
    incidents = _count(session, OperationalIncident)
    health_text = (project_root() / "app" / "monitoring" / "health.py").read_text(encoding="utf-8")
    if recovery.state != "NOT_EVALUATED" or incidents != 0 or "incidents" in health_text:
        raise ConfigError("incidents")
    row = ReliabilityIncident(
        rule_version=INCIDENTS_VERSION,
        state="unknown",
        incident_rows=0,
        health_records_incidents=False,
        evidence=_evidence("operational incidents 0; health check does not record one; missing telemetry is not healthy"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_runbook_reading(session: Session, operator: str, recorded_at: datetime) -> ReliabilityRunbook:
    """Store not_authorized. Existing documents are not an approval."""
    name = _operator(operator)
    existing = session.scalar(select(ReliabilityRunbook).where(ReliabilityRunbook.rule_version == RUNBOOKS_VERSION))
    if existing is not None:
        return existing
    incident = record_incident_reading(session, operator, recorded_at)
    if incident.state != "unknown" or incident.health_records_incidents:
        raise ConfigError("runbook")
    row = ReliabilityRunbook(
        rule_version=RUNBOOKS_VERSION,
        state="not_authorized",
        approved_runbooks=0,
        evidence=_evidence("approved runbooks 0; existing documents are not an approval"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_reliability(session: Session, operator: str, recorded_at: datetime) -> ReliabilityRelease:
    """Store not_authorized. No unit is installed and governance stays absent."""
    name = _operator(operator)
    existing = session.scalar(select(ReliabilityRelease).where(ReliabilityRelease.rule_version == RELEASE_VERSION))
    if existing is not None:
        return existing
    runbook = record_runbook_reading(session, operator, recorded_at)
    governance = session.scalar(select(func.to_regclass(literal("btbs.governance_versions"))))
    if runbook.state != "not_authorized" or runbook.approved_runbooks != 0 or _units() != 0 or governance is not None:
        raise ConfigError("release")
    row = ReliabilityRelease(
        rule_version=RELEASE_VERSION,
        state="not_authorized",
        installed_units=0,
        governance_present=False,
        evidence=_evidence("installed units 0; governance absent; no unit was installed"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_reliability_certificate(session: Session, operator: str, recorded_at: datetime) -> ReliabilityCertification:
    """Store not_authorized. A failed ingestion and an empty recovery objective are not a service certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityCertification).where(ReliabilityCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    release = record_release_reliability(session, operator, recorded_at)
    ingestion = session.scalar(select(ReliabilityIngestion).where(ReliabilityIngestion.rule_version == INGESTION_VERSION))
    recovery = session.scalar(select(ReliabilityRecovery).where(ReliabilityRecovery.rule_version == RECOVERY_VERSION))
    if (
        release.state != "not_authorized"
        or release.governance_present
        or ingestion is None
        or recovery is None
        or ingestion.state != "FAIL"
        or not ingestion.heartbeat_stale
        or recovery.state != "NOT_EVALUATED"
        or recovery.rpo_seconds is not None
        or recovery.rto_seconds is not None
    ):
        raise ConfigError("certification")
    row = ReliabilityCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "ingestion is FAIL; recovery is NOT_EVALUATED; reviewers 0; certified false; "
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


def record_reliability_stress(session: Session, operator: str, recorded_at: datetime) -> ReliabilityStress:
    """Store not_run. A clear signing scan does not stop a worker or inject an outage."""
    name = _operator(operator)
    existing = session.scalar(select(ReliabilityStress).where(ReliabilityStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    certification = record_reliability_certificate(session, operator, recorded_at)
    before_units = _units()
    before_workers = _workers()
    offenders = signing_offenders()
    if certification.state != "not_authorized" or certification.certified or before_units != 0 or before_workers != 0 or offenders:
        raise ConfigError("stress")
    row = ReliabilityStress(
        rule_version=STRESS_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        rows_changed=0,
        evidence=_evidence("signing scan clear; no outage was injected; a clear scan is not a chaos test"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _units() != before_units or _workers() != before_workers:
        raise ConfigError("stress")
    return row


def record_reliability_assurance(session: Session, operator: str, recorded_at: datetime) -> ReliabilityAssurance:
    """Store not_authorized. Operations are not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReliabilityAssurance).where(ReliabilityAssurance.rule_version == ASSURANCE_VERSION)
    )
    if existing is not None:
        return existing
    stress = record_reliability_stress(session, operator, recorded_at)
    if stress.state != "not_run" or stress.injection_run or stress.rows_changed != 0:
        raise ConfigError("assurance")
    row = ReliabilityAssurance(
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
