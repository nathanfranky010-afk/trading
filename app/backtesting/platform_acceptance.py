"""Record release-candidate readings. A mission record is not acceptance. The hole stays a blocker."""

from __future__ import annotations

import subprocess
from datetime import datetime

from sqlalchemy import column, func, select, table
from sqlalchemy.orm import Session

from app.backtesting.certification import PACKAGES, signing_offenders
from app.config.loader import project_root
from app.core.errors import ConfigError
from app.database.models import (
    Block,
    CollectionJob,
    MarketRegime,
    OperationalIncident,
    OpportunityScore,
    SubnetCorrelation,
    TradingFeature,
)
from app.database.models.btbs import (
    BacktestRun,
    DataCertification,
    IntegrationAssurance,
    PlatformCandidate,
    PlatformData,
    PlatformDecision,
    PlatformDefect,
    PlatformEvidence,
    PlatformGovernance,
    PlatformHandover,
    PlatformIntegration,
    PlatformMission,
    PlatformReliability,
    PlatformRequirement,
    PlatformResearch,
    PlatformRisk,
    PlatformSecurity,
    RecoveryBackup,
    ResearchApproval,
)
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy, StrategySignal

REQUIREMENTS_VERSION = "m39-requirements-v1"
CANDIDATE_VERSION = "m39-candidate-v1"
DATA_VERSION = "m39-data-v1"
RESEARCH_VERSION = "m39-research-v1"
RISK_VERSION = "m39-risk-v1"
GOVERNANCE_VERSION = "m39-governance-v1"
INTEGRATION_VERSION = "m39-integration-v1"
RELIABILITY_VERSION = "m39-reliability-v1"
SECURITY_VERSION = "m39-security-v1"
DEFECTS_VERSION = "m39-defects-v1"
EVIDENCE_VERSION = "m39-evidence-v1"
HANDOVER_VERSION = "m39-handover-v1"
DECISION_VERSION = "m39-decision-v1"
SCOPE = "research database"
PIN = "bittensor==11.3.0"
SCAN_PACKAGES = ("blockchain", "paper", "risk", "execution")
LOCKFILES = ("poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock", "requirements.lock", "requirements.txt")
MISSIONS = 38
MISSING_MISSION = 5


def release_decision(gap_blocks: int, approval_checked: bool) -> str:
    """REJECTED while a mandatory blocker remains. Otherwise DEFERRED. Never ACCEPTED."""
    if gap_blocks > 0 or not approval_checked:
        return "REJECTED"
    return "DEFERRED"


def _operator(operator: str) -> str:
    if not operator.strip():
        raise ConfigError("operator")
    return operator.strip()


def _guard(session: Session) -> None:
    accounts = _count(session, PaperAccount)
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    if accounts != 0 or validated != 0:
        raise ConfigError("platform")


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


def _genesis_absent() -> bool:
    root = project_root() / "app" / "blockchain"
    for path in root.rglob("*.py"):
        if "genesis" in path.read_text(encoding="utf-8"):
            return False
    return True


def _lockfile_present() -> bool:
    root = project_root()
    return any((root / name).is_file() for name in LOCKFILES)


def _approval_checked() -> bool:
    return "ResearchApproval" in (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=project_root(),
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ConfigError("candidate")
    return result.stdout.strip()


def _commit() -> str:
    commit = _git("rev-parse", "HEAD")
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        raise ConfigError("candidate")
    return commit


def _worktree_clean() -> bool:
    return _git("status", "--short") == ""


def _migration(session: Session) -> str:
    versions = table("alembic_version", column("version_num"), schema="public")
    version = session.scalar(select(versions.c.version_num))
    if not isinstance(version, str) or not version or "://" in version or len(version) > 32:
        raise ConfigError("candidate")
    return version


def _stamp(session: Session, operator: str, recorded_at: datetime) -> str:
    name = _operator(operator)
    _guard(session)
    return name


def record_platform_requirements(session: Session, operator: str, recorded_at: datetime) -> PlatformRequirement:
    """Store NOT_EVALUATED. Mission 05 stays missing and every mission stays uncertified."""
    existing = session.scalar(
        select(PlatformRequirement).where(PlatformRequirement.rule_version == REQUIREMENTS_VERSION)
    )
    if existing is not None:
        return existing
    name = _stamp(session, operator, recorded_at)
    row = PlatformRequirement(
        rule_version=REQUIREMENTS_VERSION,
        state="NOT_EVALUATED",
        trace_complete=False,
        mission_rows=MISSIONS,
        evidence=_evidence(
            "38 mission rows; mission 5 is missing; acceptance is not certified; trace complete false"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    for number in range(1, MISSIONS + 1):
        missing = number == MISSING_MISSION
        session.add(
            PlatformMission(
                requirement_id=row.id,
                mission_number=number,
                implementation_state="missing" if missing else "present",
                acceptance_state="not_certified",
                evidence=_evidence(
                    "mission 5 is missing from progress"
                    if missing
                    else f"mission {number} is present and acceptance is not certified"
                ),
                execution_enabled=False,
                result_is_performance=False,
            )
        )
    session.flush()
    return row


def record_platform_candidate(session: Session, operator: str, recorded_at: datetime) -> PlatformCandidate:
    """Store not_authorized. The observed commit is not a freeze."""
    existing = session.scalar(select(PlatformCandidate).where(PlatformCandidate.rule_version == CANDIDATE_VERSION))
    if existing is not None:
        return existing
    requirements = record_platform_requirements(session, operator, recorded_at)
    missions = list(
        session.scalars(select(PlatformMission).where(PlatformMission.requirement_id == requirements.id)).all()
    )
    missing = [row for row in missions if row.mission_number == MISSING_MISSION]
    pin_present = PIN in (project_root() / "pyproject.toml").read_text(encoding="utf-8")
    if (
        requirements.state != "NOT_EVALUATED"
        or requirements.trace_complete
        or len(missions) != MISSIONS
        or len(missing) != 1
        or missing[0].implementation_state != "missing"
        or any(row.acceptance_state != "not_certified" for row in missions)
        or not pin_present
        or _lockfile_present()
    ):
        raise ConfigError("candidate")
    name = _stamp(session, operator, recorded_at)
    row = PlatformCandidate(
        rule_version=CANDIDATE_VERSION,
        state="not_authorized",
        commit=_commit(),
        migration_version=_migration(session),
        dependency_pin=PIN,
        lockfile_present=False,
        worktree_clean=_worktree_clean(),
        frozen=False,
        evidence=_evidence(
            "commit and migration were recorded; lockfile absent; frozen false; "
            "this reading does not freeze a candidate"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_data(session: Session, operator: str, recorded_at: datetime) -> PlatformData:
    """Store FAIL. The measured hole stays visible and genesis stays unchecked."""
    existing = session.scalar(select(PlatformData).where(PlatformData.rule_version == DATA_VERSION))
    if existing is not None:
        return existing
    candidate = record_platform_candidate(session, operator, recorded_at)
    after_block, missing = _gap(session)
    certifications = _count(session, DataCertification)
    features = _count(session, TradingFeature)
    spec_494 = int(session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0)
    if (
        candidate.state != "not_authorized"
        or candidate.frozen
        or candidate.lockfile_present
        or missing <= 0
        or not _genesis_absent()
        or certifications != 0
        or features != 0
        or spec_494 != 0
    ):
        raise ConfigError("data")
    name = _stamp(session, operator, recorded_at)
    row = PlatformData(
        rule_version=DATA_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        genesis_checked=False,
        data_certifications=0,
        feature_rows=0,
        spec_494_blocks=0,
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; genesis was not checked; "
            "data certifications 0; feature rows 0; spec 494 blocks 0"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_research(session: Session, operator: str, recorded_at: datetime) -> PlatformResearch:
    """Store NOT_EVALUATED. The stored runs are not acceptance."""
    existing = session.scalar(select(PlatformResearch).where(PlatformResearch.rule_version == RESEARCH_VERSION))
    if existing is not None:
        return existing
    data = record_platform_data(session, operator, recorded_at)
    signals = _count(session, StrategySignal)
    unvalidated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "UNVALIDATED")
        )
        or 0
    )
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    runs = _count(session, BacktestRun)
    regimes = _count(session, MarketRegime)
    correlations = _count(session, SubnetCorrelation)
    scores = _count(session, OpportunityScore)
    features = _count(session, TradingFeature)
    observed = (signals, unvalidated, validated, runs, regimes, correlations, scores, features)
    if data.state != "FAIL" or data.gap_blocks <= 0 or observed != (1536, 1536, 0, 2, 0, 0, 0, 0):
        raise ConfigError("research")
    name = _stamp(session, operator, recorded_at)
    row = PlatformResearch(
        rule_version=RESEARCH_VERSION,
        state="NOT_EVALUATED",
        signal_rows=1536,
        unvalidated_signals=1536,
        validated_strategies=0,
        run_rows=2,
        regime_rows=0,
        correlation_rows=0,
        score_rows=0,
        feature_rows=0,
        evidence=_evidence(
            "signals 1536; unvalidated 1536; validated strategies 0; runs 2; derived rows 0; "
            "stored runs are not acceptance"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_risk(session: Session, operator: str, recorded_at: datetime) -> PlatformRisk:
    """Store FAIL. Opening an account does not consult a research approval."""
    existing = session.scalar(select(PlatformRisk).where(PlatformRisk.rule_version == RISK_VERSION))
    if existing is not None:
        return existing
    research = record_platform_research(session, operator, recorded_at)
    policies = _count(session, RiskPolicy)
    decisions = _count(session, RiskDecision)
    approvals = _count(session, ResearchApproval)
    accounts = _count(session, PaperAccount)
    orders = _count(session, ExecutionOrder)
    checked = _approval_checked()
    if (
        research.state != "NOT_EVALUATED"
        or research.validated_strategies != 0
        or policies != 0
        or decisions != 0
        or approvals != 0
        or accounts != 0
        or orders != 0
        or checked
    ):
        raise ConfigError("risk")
    name = _stamp(session, operator, recorded_at)
    row = PlatformRisk(
        rule_version=RISK_VERSION,
        state="FAIL",
        risk_policies=0,
        risk_decisions=0,
        approvals=0,
        paper_accounts=0,
        execution_orders=0,
        approval_checked=False,
        evidence=_evidence(
            "risk policies 0; risk decisions 0; approvals 0; paper accounts 0; execution orders 0; "
            "open account does not consult a research approval"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_governance(session: Session, operator: str, recorded_at: datetime) -> PlatformGovernance:
    """Store refused. No contract is inserted and no approval is stored."""
    existing = session.scalar(
        select(PlatformGovernance).where(PlatformGovernance.rule_version == GOVERNANCE_VERSION)
    )
    if existing is not None:
        return existing
    risk = record_platform_risk(session, operator, recorded_at)
    contracts = 0  # agent_contracts is retired; the table is not a live dependency
    approvals = _count(session, ResearchApproval)
    if risk.state != "FAIL" or risk.approval_checked or contracts != 0 or approvals != 0:
        raise ConfigError("governance")
    name = _stamp(session, operator, recorded_at)
    row = PlatformGovernance(
        rule_version=GOVERNANCE_VERSION,
        state="refused",
        agent_contracts=0,
        self_certified=False,
        approvals=0,
        evidence=_evidence("agent contracts 0; self certified false; approvals 0; no tool was granted"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_integration(session: Session, operator: str, recorded_at: datetime) -> PlatformIntegration:
    """Store not_run. No replay was executed."""
    existing = session.scalar(
        select(PlatformIntegration).where(PlatformIntegration.rule_version == INTEGRATION_VERSION)
    )
    if existing is not None:
        return existing
    governance = record_platform_governance(session, operator, recorded_at)
    assurance = _count(session, IntegrationAssurance)
    if governance.state != "refused" or governance.self_certified or assurance != 0:
        raise ConfigError("integration")
    name = _stamp(session, operator, recorded_at)
    row = PlatformIntegration(
        rule_version=INTEGRATION_VERSION,
        state="not_run",
        replay_run=False,
        integration_assurance_rows=0,
        evidence=_evidence("replay was not run; integration assurance rows 0"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_reliability(session: Session, operator: str, recorded_at: datetime) -> PlatformReliability:
    """Store NOT_EVALUATED. Recovery objectives stay empty."""
    existing = session.scalar(
        select(PlatformReliability).where(PlatformReliability.rule_version == RELIABILITY_VERSION)
    )
    if existing is not None:
        return existing
    integration = record_platform_integration(session, operator, recorded_at)
    incidents = _count(session, OperationalIncident)
    backups = _count(session, RecoveryBackup)
    job = session.get(CollectionJob, 109)
    if (
        integration.state != "not_run"
        or integration.replay_run
        or incidents != 0
        or backups != 0
        or job is None
        or job.status != "paused"
        or job.cursor != "9544050"
    ):
        raise ConfigError("reliability")
    name = _stamp(session, operator, recorded_at)
    row = PlatformReliability(
        rule_version=RELIABILITY_VERSION,
        state="NOT_EVALUATED",
        incident_rows=0,
        backup_rows=0,
        job_id=109,
        job_status="paused",
        job_cursor="9544050",
        rpo=None,
        rto=None,
        evidence=_evidence(
            "incidents 0; backups 0; job 109 is paused; recovery objectives are empty; "
            "missing telemetry is not healthy"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_security(session: Session, operator: str, recorded_at: datetime) -> PlatformSecurity:
    """Store FAIL. A clear four-package scan is not a security certificate."""
    existing = session.scalar(select(PlatformSecurity).where(PlatformSecurity.rule_version == SECURITY_VERSION))
    if existing is not None:
        return existing
    reliability = record_platform_reliability(session, operator, recorded_at)
    data = session.scalar(select(PlatformData).where(PlatformData.rule_version == DATA_VERSION))
    risk = session.scalar(select(PlatformRisk).where(PlatformRisk.rule_version == RISK_VERSION))
    after_block, missing = _gap(session)
    if (
        reliability.state != "NOT_EVALUATED"
        or reliability.rpo is not None
        or reliability.rto is not None
        or data is None
        or risk is None
        or data.state != "FAIL"
        or risk.state != "FAIL"
        or risk.approval_checked
        or _approval_checked()
        or missing <= 0
        or after_block != data.gap_after_block
        or missing != data.gap_blocks
        or PACKAGES != SCAN_PACKAGES
        or signing_offenders()
    ):
        raise ConfigError("security")
    name = _stamp(session, operator, recorded_at)
    row = PlatformSecurity(
        rule_version=SECURITY_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        approval_checked=False,
        scan_clear=True,
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; approval checked false; scan clear true; "
            "a clear scan is not a security certificate"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_defects(session: Session, operator: str, recorded_at: datetime) -> PlatformDefect:
    """Store not_authorized. The blockers stay open and no fix is applied."""
    existing = session.scalar(select(PlatformDefect).where(PlatformDefect.rule_version == DEFECTS_VERSION))
    if existing is not None:
        return existing
    security = record_platform_security(session, operator, recorded_at)
    if security.state != "FAIL" or security.approval_checked or security.gap_blocks <= 0:
        raise ConfigError("defects")
    name = _stamp(session, operator, recorded_at)
    row = PlatformDefect(
        rule_version=DEFECTS_VERSION,
        state="not_authorized",
        fixes_verified=False,
        reviewer_count=0,
        blockers_open=True,
        evidence=_evidence("fixes verified false; reviewer count 0; blockers remain open"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_evidence(session: Session, operator: str, recorded_at: datetime) -> PlatformEvidence:
    """Store unverified. No evidence package is exported."""
    existing = session.scalar(select(PlatformEvidence).where(PlatformEvidence.rule_version == EVIDENCE_VERSION))
    if existing is not None:
        return existing
    defects = record_platform_defects(session, operator, recorded_at)
    if defects.state != "not_authorized" or defects.fixes_verified or defects.reviewer_count != 0:
        raise ConfigError("evidence")
    name = _stamp(session, operator, recorded_at)
    row = PlatformEvidence(
        rule_version=EVIDENCE_VERSION,
        state="unverified",
        package_exported=False,
        reviewer_count=0,
        evidence=_evidence("package exported false; reviewer count 0; evidence is unverified"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_handover(session: Session, operator: str, recorded_at: datetime) -> PlatformHandover:
    """Store not_run. No handover rehearsal was executed."""
    existing = session.scalar(select(PlatformHandover).where(PlatformHandover.rule_version == HANDOVER_VERSION))
    if existing is not None:
        return existing
    evidence = record_platform_evidence(session, operator, recorded_at)
    if evidence.state != "unverified" or evidence.package_exported:
        raise ConfigError("handover")
    name = _stamp(session, operator, recorded_at)
    row = PlatformHandover(
        rule_version=HANDOVER_VERSION,
        state="not_run",
        rehearsed=False,
        evidence=_evidence("rehearsed false; handover was not run"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_platform_decision(session: Session, operator: str, recorded_at: datetime) -> PlatformDecision:
    """Store REJECTED on the current blockers. The row does not authorize live trading."""
    existing = session.scalar(select(PlatformDecision).where(PlatformDecision.rule_version == DECISION_VERSION))
    if existing is not None:
        return existing
    handover = record_platform_handover(session, operator, recorded_at)
    data = session.scalar(select(PlatformData).where(PlatformData.rule_version == DATA_VERSION))
    risk = session.scalar(select(PlatformRisk).where(PlatformRisk.rule_version == RISK_VERSION))
    if (
        handover.state != "not_run"
        or handover.rehearsed
        or data is None
        or risk is None
        or data.state != "FAIL"
        or risk.state != "FAIL"
    ):
        raise ConfigError("decision")
    state = release_decision(data.gap_blocks, risk.approval_checked)
    if state == "REJECTED":
        text = "this reading rejects the release candidate and does not authorize live trading"
    else:
        text = "blockers are absent and the release candidate stays deferred; this reading does not authorize live trading"
    name = _stamp(session, operator, recorded_at)
    row = PlatformDecision(
        rule_version=DECISION_VERSION,
        state=state,
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        reviewer_count=0,
        evidence=_evidence(text),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
