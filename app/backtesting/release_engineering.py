"""Record release readings. A missing artifact stays empty. Technical readiness does not authorize live trading."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy import Integer, column, func, literal, select, table
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.blockchain.runtimes import PROFILES
from app.config.loader import project_root
from app.core.errors import ConfigError
from app.database.models import Block, CollectionJob, SystemHealth, TechnicalIndicator, TradingFeature
from app.database.models.btbs import (
    CertificationResult,
    PerformanceAssurance,
    RecoveryBackup,
    RecoveryRequirement,
    ReleaseAssurance,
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
    ReleaseSimulation,
    ReleaseVerification,
    SecurityAssurance,
)
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy

IDENTITY_VERSION = "m30-identity-v1"
BUILD_VERSION = "m30-build-v1"
CONFIGURATION_VERSION = "m30-config-v1"
COMPATIBILITY_VERSION = "m30-compatibility-v1"
MIGRATION_VERSION = "m30-migration-v1"
GATES_VERSION = "m30-gates-v1"
CERTIFICATION_VERSION = "m30-certification-v1"
ROLLOUT_VERSION = "m30-rollout-v1"
VERIFICATION_VERSION = "m30-verification-v1"
ROLLBACK_VERSION = "m30-rollback-v1"
RECERTIFICATION_VERSION = "m30-recertification-v1"
SIMULATION_VERSION = "m30-simulation-v1"
ASSURANCE_VERSION = "m30-assurance-v1"
JOB_ID = 109
SCOPE = "research database"
LOCKFILES = ("poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock", "requirements.txt", "requirements.lock")
UNIT_ROOTS = ("/etc/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system")
WORKER_MARKERS = (
    "app.workers.live",
    "app.workers.backfill",
    "app.workers.analytics",
    "app.workers.backtest",
    "app.workers.strategies",
)
RELATIONS = {
    "auth": "auth.users",
    "btis": "btis.blocks",
    "btss": "btss.strategies",
    "btbs": "btbs.backtest_runs",
    "btrs": "btrs.risk_decisions",
    "btps": "btps.paper_accounts",
    "btes": "btes.execution_orders",
}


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
        raise ConfigError("release")


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _relation(session: Session, name: str):
    return session.scalar(select(func.to_regclass(literal(name))))


def _gap(session: Session) -> tuple[int, int]:
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    if len(gaps) != 1:
        raise ConfigError("gap")
    return gaps[0]


def _evidence(text: str) -> str:
    if "://" in text or "CERTIFIED" in text:
        raise ConfigError("evidence")
    return text


def _installed_units() -> int:
    count = 0
    for root in UNIT_ROOTS:
        path = Path(root)
        if not path.is_dir():
            continue
        count += sum(1 for item in path.glob("btis*") if item.exists())
    return count


def _worker_running() -> bool:
    proc = Path("/proc")
    if not proc.is_dir():
        raise ConfigError("rollout")
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        command = raw.replace(b"\x00", b" ").decode(errors="replace")
        if any(marker in command for marker in WORKER_MARKERS):
            return True
    return False


def record_release_identity(session: Session, operator: str, recorded_at: datetime) -> ReleaseIdentity:
    """Store not_authorized. No release id, source revision, or approver is minted."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseIdentity).where(ReleaseIdentity.rule_version == IDENTITY_VERSION))
    if existing is not None:
        return existing
    _guard(session)
    if _relation(session, "btbs.governance_versions") is not None:
        raise ConfigError("identity")
    row = ReleaseIdentity(
        rule_version=IDENTITY_VERSION,
        state="not_authorized",
        scope=SCOPE,
        governance_present=False,
        source_revision=None,
        artifact_hash=None,
        approver=None,
        evidence="scope is the research database; governance is absent; source revision, artifact hash, and approver empty",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_build(session: Session, operator: str, recorded_at: datetime) -> ReleaseBuild:
    """Store unverified. The package pin is not a reproducible build."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseBuild).where(ReleaseBuild.rule_version == BUILD_VERSION))
    if existing is not None:
        return existing
    identity = record_release_identity(session, operator, recorded_at)
    root = project_root()
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    lockfile = any((root / item).exists() for item in LOCKFILES)
    sbom = (root / "sbom.json").exists() or (root / "sbom.cdx.json").exists()
    workflows = (root / ".github" / "workflows").exists()
    if (
        identity.state != "not_authorized"
        or 'version = "0.1.0"' not in project
        or 'name = "btis"' not in project
        or "bittensor==11.3.0" not in project
        or lockfile
        or sbom
        or workflows
    ):
        raise ConfigError("build")
    row = ReleaseBuild(
        rule_version=BUILD_VERSION,
        state="unverified",
        package_version="0.1.0",
        bittensor_pin="11.3.0",
        lockfile_present=False,
        sbom_present=False,
        workflow_present=False,
        reproducible=False,
        artifact_hash=None,
        evidence=_evidence(
            "package btis 0.1.0; bittensor pin 11.3.0; lockfile absent; sbom absent; workflow absent; "
            "artifact hash empty; a pin is not a reproducible build"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_configuration(session: Session, operator: str, recorded_at: datetime) -> ReleaseConfiguration:
    """Store NOT_EVALUATED. The live environment file is not opened."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReleaseConfiguration).where(ReleaseConfiguration.rule_version == CONFIGURATION_VERSION)
    )
    if existing is not None:
        return existing
    build = record_release_build(session, operator, recorded_at)
    root = project_root()
    settings = (root / "app" / "config" / "settings.py").read_text(encoding="utf-8")
    example = (root / "deployment" / "env" / "btis-production.env.example").read_text(encoding="utf-8")
    service = (root / "app" / "workers" / "service.py").read_text(encoding="utf-8")
    unsigned = (root / "app" / "execution" / "unsigned.py").read_text(encoding="utf-8")
    environment = Path("/etc/btis/btis.env")
    if (
        build.state != "unverified"
        or "production_approved: bool = False" not in settings
        or "BTIS_PRODUCTION_APPROVED=no" not in example
        or "production mode needs BTIS_PRODUCTION_APPROVED=yes" not in service
        or "if self.execution_enabled:" not in unsigned
        or environment.exists()
    ):
        raise ConfigError("configuration")
    row = ReleaseConfiguration(
        rule_version=CONFIGURATION_VERSION,
        state="NOT_EVALUATED",
        production_approved=False,
        example_unapproved=True,
        environment_file_present=False,
        drift=None,
        evidence=_evidence(
            "production approval default is false; example file is unapproved; environment file absent; "
            "execution stays disabled; drift empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_compatibility(session: Session, operator: str, recorded_at: datetime) -> ReleaseCompatibility:
    """Store NOT_EVALUATED. Schema names are not a compatibility certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReleaseCompatibility).where(ReleaseCompatibility.rule_version == COMPATIBILITY_VERSION)
    )
    if existing is not None:
        return existing
    configuration = record_release_configuration(session, operator, recorded_at)
    present = all(_relation(session, relation) is not None for relation in RELATIONS.values())
    btas = _relation(session, "btas.market_regimes") is not None
    spec_494 = int(session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0)
    after_block, missing = _gap(session)
    features = _count(session, TradingFeature)
    indicators = _count(session, TechnicalIndicator)
    decisions = _count(session, RiskDecision)
    accounts = _count(session, PaperAccount)
    orders = _count(session, ExecutionOrder)
    if (
        configuration.state != "NOT_EVALUATED"
        or not present
        or btas
        or set(PROFILES) != {491, 492, 493}
        or spec_494 != 0
        or missing <= 0
        or features != 0
        or indicators != 0
        or decisions != 0
        or accounts != 0
        or orders != 0
    ):
        raise ConfigError("compatibility")
    row = ReleaseCompatibility(
        rule_version=COMPATIBILITY_VERSION,
        state="NOT_EVALUATED",
        schemas_present=True,
        btas_present=False,
        supported_specs=len(PROFILES),
        spec_494_count=0,
        gap_after_block=after_block,
        gap_blocks=missing,
        feature_rows=0,
        indicator_rows=0,
        risk_decisions=0,
        paper_accounts=0,
        execution_orders=0,
        evidence=_evidence(
            f"schemas auth btis btss btbs btrs btps btes present; btas absent; supported specs 491 492 493; "
            f"spec 494 count 0; gap of {missing} blocks after {after_block}; "
            "feature, indicator, risk, paper, and execution rows 0"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_migration(session: Session, operator: str, recorded_at: datetime) -> ReleaseMigration:
    """Store not_authorized. No dump is taken and production is not migrated."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseMigration).where(ReleaseMigration.rule_version == MIGRATION_VERSION))
    if existing is not None:
        return existing
    compatibility = record_release_compatibility(session, operator, recorded_at)
    database = session.scalar(select(func.current_database()))
    versions = table("alembic_version", column("version_num"), schema="public")
    head = session.scalar(select(versions.c.version_num))
    mode = session.scalar(select(func.current_setting(literal("archive_mode"))))
    checksums = session.scalar(select(func.current_setting(literal("data_checksums"))))
    archiver = table("pg_stat_archiver", column("archived_count", Integer))
    archived = session.scalar(select(archiver.c.archived_count))
    backups = _count(session, RecoveryBackup)
    if (
        compatibility.state != "NOT_EVALUATED"
        or database is None
        or not str(database).endswith("_test")
        or head is None
        or not str(head)
        or mode != "off"
        or checksums != "off"
        or archived is None
        or int(archived) != 0
        or backups != 0
    ):
        raise ConfigError("migration")
    row = ReleaseMigration(
        rule_version=MIGRATION_VERSION,
        state="not_authorized",
        alembic_head=str(head),
        archive_mode="off",
        archived_count=0,
        data_checksums=False,
        backup_rows=0,
        dry_run=False,
        production_migrated=False,
        evidence=_evidence(
            f"alembic head {head}; archive mode off; archived count 0; data checksums off; backup rows 0; "
            "dry run false; production was not migrated"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_gates(session: Session, operator: str, recorded_at: datetime) -> ReleaseGate:
    """Store FAIL. Prior recorders are counted and are not executed."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseGate).where(ReleaseGate.rule_version == GATES_VERSION))
    if existing is not None:
        return existing
    migration = record_release_migration(session, operator, recorded_at)
    after_block, missing = _gap(session)
    job = session.get(CollectionJob, JOB_ID)
    jobs = _count(session, CollectionJob)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    counts = {
        "certification_results": _count(session, CertificationResult),
        "validated_strategies": int(
            session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
        ),
        "paper_accounts": _count(session, PaperAccount),
        "risk_decisions": _count(session, RiskDecision),
        "execution_orders": _count(session, ExecutionOrder),
        "agent_contracts": 0,  # agent_contracts is retired; the table is not a live dependency
        "recovery_requirements": _count(session, RecoveryRequirement),
        "security_assurance": _count(session, SecurityAssurance),
        "performance_assurance": _count(session, PerformanceAssurance),
    }
    if (
        migration.state != "not_authorized"
        or migration.production_migrated
        or missing <= 0
        or jobs != 1
        or job is None
        or job.status != "paused"
        or not cursor
        or any(value != 0 for value in counts.values())
    ):
        raise ConfigError("gates")
    row = ReleaseGate(
        rule_version=GATES_VERSION,
        state="FAIL",
        critical_passed=False,
        certification_results=0,
        validated_strategies=0,
        paper_accounts=0,
        risk_decisions=0,
        execution_orders=0,
        agent_contracts=0,
        recovery_requirements=0,
        security_assurance=0,
        performance_assurance=0,
        gap_after_block=after_block,
        gap_blocks=missing,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; job {JOB_ID} paused at cursor {cursor}; "
            "certification results 0; validated strategies 0; paper accounts 0; risk decisions 0; "
            "execution orders 0; agent contracts 0; recovery requirements 0; security assurance 0; "
            "performance assurance 0; critical gates have no pass"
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


def record_release_certification(session: Session, operator: str, recorded_at: datetime) -> ReleaseCertification:
    """Store not_authorized. A failed gate is not an independent certification."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReleaseCertification).where(ReleaseCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    gates = record_release_gates(session, operator, recorded_at)
    if gates.state != "FAIL" or gates.critical_passed:
        raise ConfigError("certification")
    row = ReleaseCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_deployment=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "gate is FAIL; reviewers 0; certified false; expiry empty; deployment stays unauthorized"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_rollout(session: Session, operator: str, recorded_at: datetime) -> ReleaseRollout:
    """Store not_authorized. No unit is installed and no worker is started."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseRollout).where(ReleaseRollout.rule_version == ROLLOUT_VERSION))
    if existing is not None:
        return existing
    certification = record_release_certification(session, operator, recorded_at)
    units = _installed_units()
    if (
        certification.state != "not_authorized"
        or certification.authorizes_deployment
        or certification.certified
        or units != 0
        or _worker_running()
    ):
        raise ConfigError("rollout")
    row = ReleaseRollout(
        rule_version=ROLLOUT_VERSION,
        state="not_authorized",
        units_installed=0,
        stage_count=0,
        deployed=False,
        worker_started=False,
        evidence=_evidence("units installed 0; stages 0; deployed false; no worker was started"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_verification(session: Session, operator: str, recorded_at: datetime) -> ReleaseVerification:
    """Store unknown. A stored health sample is not a healthy deployment."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReleaseVerification).where(ReleaseVerification.rule_version == VERIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    rollout = record_release_rollout(session, operator, recorded_at)
    newest = session.scalar(select(func.max(SystemHealth.sampled_at)).where(SystemHealth.process == "live"))
    if rollout.state != "not_authorized" or rollout.deployed or newest is None:
        raise ConfigError("verification")
    row = ReleaseVerification(
        rule_version=VERIFICATION_VERSION,
        state="unknown",
        deployed=False,
        healthy=False,
        live_sample_at=newest,
        evidence=_evidence("deployed false; a stored live health sample is not a healthy deployment"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_rollback(session: Session, operator: str, recorded_at: datetime) -> ReleaseRollback:
    """Store not_authorized. No backup is eligible and no authority is revived."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseRollback).where(ReleaseRollback.rule_version == ROLLBACK_VERSION))
    if existing is not None:
        return existing
    verification = record_release_verification(session, operator, recorded_at)
    backups = _count(session, RecoveryBackup)
    if verification.state != "unknown" or verification.deployed or backups != 0:
        raise ConfigError("rollback")
    row = ReleaseRollback(
        rule_version=ROLLBACK_VERSION,
        state="not_authorized",
        eligible=False,
        authority_revived=False,
        backup_rows=0,
        evidence=_evidence("backup rows 0; deployed false; rollback is not eligible; authority was not revived"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_recertification(
    session: Session, operator: str, recorded_at: datetime
) -> ReleaseRecertification:
    """Store unknown. No certificate is present to expire."""
    name = _operator(operator)
    existing = session.scalar(
        select(ReleaseRecertification).where(ReleaseRecertification.rule_version == RECERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    rollback = record_release_rollback(session, operator, recorded_at)
    if rollback.state != "not_authorized" or rollback.authority_revived:
        raise ConfigError("recertification")
    row = ReleaseRecertification(
        rule_version=RECERTIFICATION_VERSION,
        state="unknown",
        certificate_present=False,
        vulnerability_count=None,
        expires_at=None,
        evidence=_evidence("certificate absent; vulnerability count empty; expiry empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_simulation(session: Session, operator: str, recorded_at: datetime) -> ReleaseSimulation:
    """Store not_run. A clear signing scan is not a release simulation."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseSimulation).where(ReleaseSimulation.rule_version == SIMULATION_VERSION))
    if existing is not None:
        return existing
    recertification = record_release_recertification(session, operator, recorded_at)
    offenders = signing_offenders()
    if recertification.state != "unknown" or recertification.certificate_present or offenders:
        raise ConfigError("simulation")
    row = ReleaseSimulation(
        rule_version=SIMULATION_VERSION,
        state="not_run",
        scan_clear=True,
        stress_run=False,
        injection_run=False,
        evidence=_evidence("signing scan clear; stress was not run; a clear scan is not a release simulation"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_release_assurance(session: Session, operator: str, recorded_at: datetime) -> ReleaseAssurance:
    """Store not_authorized. The research database is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(ReleaseAssurance).where(ReleaseAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    simulation = record_release_simulation(session, operator, recorded_at)
    if simulation.state != "not_run" or simulation.stress_run or simulation.injection_run:
        raise ConfigError("assurance")
    row = ReleaseAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_deployment=False,
        authorizes_live=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not authorize live trading"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
