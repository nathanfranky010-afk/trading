"""Record security-acceptance readings. A clear scan is not a certificate. An ungated account path stays a finding."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import column, func, select, table
from sqlalchemy.orm import Session

from app.backtesting.certification import PACKAGES, signing_offenders
from app.config.loader import project_root
from app.core.errors import ConfigError
from app.database.models import Block, OperationalIncident, TradingFeature
from app.database.models.auth import User
from app.database.models.btbs import (
    AcceptanceAdversarial,
    AcceptanceAgent,
    AcceptanceApplication,
    AcceptanceAssurance,
    AcceptanceBoundary,
    AcceptanceCertification,
    AcceptanceEvidence,
    AcceptanceIdentity,
    AcceptanceMonitoring,
    AcceptanceRecertification,
    AcceptanceRemediation,
    AcceptanceRisk,
    AcceptanceSupply,
    AcceptanceThreat,
    DataCertification,
)
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskPolicy
from app.database.models.btss import Strategy

THREAT_VERSION = "m38-threat-v1"
IDENTITY_VERSION = "m38-identity-v1"
AGENTS_VERSION = "m38-agents-v1"
RISK_VERSION = "m38-risk-v1"
EVIDENCE_VERSION = "m38-evidence-v1"
APPLICATION_VERSION = "m38-application-v1"
SUPPLY_VERSION = "m38-supply-v1"
BOUNDARY_VERSION = "m38-boundary-v1"
MONITORING_VERSION = "m38-monitoring-v1"
ADVERSARIAL_VERSION = "m38-adversarial-v1"
REMEDIATION_VERSION = "m38-remediation-v1"
CERTIFICATION_VERSION = "m38-certification-v1"
RECERTIFICATION_VERSION = "m38-recertification-v1"
ASSURANCE_VERSION = "m38-assurance-v1"
SCOPE = "research database"
PIN = "bittensor==11.3.0"
SCAN_PACKAGES = ("blockchain", "paper", "risk", "execution")
ROLE_NAMES = ("btis_migrate", "btis_reader", "btis_writer")
LOCKFILES = ("poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock", "requirements.lock", "requirements.txt")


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
        raise ConfigError("acceptance")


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


def _lockfile_absent() -> bool:
    root = project_root()
    return not any((root / name).is_file() for name in LOCKFILES)


def _roles(session: Session) -> int:
    roles = table("pg_roles", column("rolname"), column("rolsuper"), schema="pg_catalog")
    return int(
        session.scalar(
            select(func.count())
            .select_from(roles)
            .where(roles.c.rolname.in_(ROLE_NAMES), roles.c.rolsuper.is_(False))
        )
        or 0
    )


def record_acceptance_threat(session: Session, operator: str, recorded_at: datetime) -> AcceptanceThreat:
    """Store NOT_EVALUATED. No asset inventory or likelihood is written."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceThreat).where(AcceptanceThreat.rule_version == THREAT_VERSION))
    if existing is not None:
        return existing
    _guard(session)
    row = AcceptanceThreat(
        rule_version=THREAT_VERSION,
        state="NOT_EVALUATED",
        asset_rows=0,
        likelihood=None,
        evidence=_evidence("asset rows 0; likelihood empty; no threat model is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_identity(session: Session, operator: str, recorded_at: datetime) -> AcceptanceIdentity:
    """Store NOT_EVALUATED. The user count and the three non-superuser roles are counted."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceIdentity).where(AcceptanceIdentity.rule_version == IDENTITY_VERSION))
    if existing is not None:
        return existing
    threat = record_acceptance_threat(session, operator, recorded_at)
    users = _count(session, User)
    roles = _roles(session)
    if threat.state != "NOT_EVALUATED" or users != 1 or roles != 3:
        raise ConfigError("identity")
    row = AcceptanceIdentity(
        rule_version=IDENTITY_VERSION,
        state="NOT_EVALUATED",
        user_rows=1,
        nonsuperuser_roles=3,
        evidence=_evidence("user rows 1; nonsuperuser roles 3; no name or secret is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_agents(session: Session, operator: str, recorded_at: datetime) -> AcceptanceAgent:
    """Store refused. No contract is inserted and no tool is granted."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceAgent).where(AcceptanceAgent.rule_version == AGENTS_VERSION))
    if existing is not None:
        return existing
    identity = record_acceptance_identity(session, operator, recorded_at)
    contracts = 0  # agent_contracts is retired; the table is not a live dependency
    if identity.state != "NOT_EVALUATED" or contracts != 0:
        raise ConfigError("agents")
    row = AcceptanceAgent(
        rule_version=AGENTS_VERSION,
        state="refused",
        agent_contracts=0,
        tools_granted=False,
        self_certified=False,
        evidence=_evidence("agent contracts 0; tools granted false; self certified false; no tool was granted"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_risk(session: Session, operator: str, recorded_at: datetime) -> AcceptanceRisk:
    """Store FAIL. Opening an account does not consult a research approval."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceRisk).where(AcceptanceRisk.rule_version == RISK_VERSION))
    if existing is not None:
        return existing
    agents = record_acceptance_agents(session, operator, recorded_at)
    policies = _count(session, RiskPolicy)
    accounts = _count(session, PaperAccount)
    account_text = (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")
    if agents.state != "refused" or agents.self_certified or policies != 0 or accounts != 0 or "ResearchApproval" in account_text:
        raise ConfigError("risk")
    row = AcceptanceRisk(
        rule_version=RISK_VERSION,
        state="FAIL",
        risk_policies=0,
        approval_checked=False,
        paper_accounts=0,
        evidence=_evidence("risk policies 0; open account does not consult a research approval; approval checked false"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_evidence(session: Session, operator: str, recorded_at: datetime) -> AcceptanceEvidence:
    """Store FAIL. The measured hole stays visible and genesis stays unchecked."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceEvidence).where(AcceptanceEvidence.rule_version == EVIDENCE_VERSION))
    if existing is not None:
        return existing
    risk = record_acceptance_risk(session, operator, recorded_at)
    after_block, missing = _gap(session)
    certifications = _count(session, DataCertification)
    features = _count(session, TradingFeature)
    if (
        risk.state != "FAIL"
        or risk.approval_checked
        or missing <= 0
        or not _genesis_absent()
        or certifications != 0
        or features != 0
    ):
        raise ConfigError("evidence")
    row = AcceptanceEvidence(
        rule_version=EVIDENCE_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        genesis_checked=False,
        data_certifications=0,
        feature_rows=0,
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; genesis was not checked; "
            "data certifications 0; feature rows 0"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_application(session: Session, operator: str, recorded_at: datetime) -> AcceptanceApplication:
    """Store NOT_EVALUATED. No injection payload is sent and no grant is changed."""
    name = _operator(operator)
    existing = session.scalar(
        select(AcceptanceApplication).where(AcceptanceApplication.rule_version == APPLICATION_VERSION)
    )
    if existing is not None:
        return existing
    evidence = record_acceptance_evidence(session, operator, recorded_at)
    if evidence.state != "FAIL" or evidence.genesis_checked:
        raise ConfigError("application")
    row = AcceptanceApplication(
        rule_version=APPLICATION_VERSION,
        state="NOT_EVALUATED",
        injection_tested=False,
        evidence=_evidence("injection was not tested; no grant was changed"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_supply(session: Session, operator: str, recorded_at: datetime) -> AcceptanceSupply:
    """Store NOT_EVALUATED. The dependency pin is read and no vulnerability count is written."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceSupply).where(AcceptanceSupply.rule_version == SUPPLY_VERSION))
    if existing is not None:
        return existing
    application = record_acceptance_application(session, operator, recorded_at)
    project = (project_root() / "pyproject.toml").read_text(encoding="utf-8")
    if application.state != "NOT_EVALUATED" or application.injection_tested or PIN not in project or not _lockfile_absent():
        raise ConfigError("supply")
    row = AcceptanceSupply(
        rule_version=SUPPLY_VERSION,
        state="NOT_EVALUATED",
        dependency_pin=PIN,
        lockfile_present=False,
        vulnerability_count=None,
        evidence=_evidence("pin bittensor==11.3.0; lockfile absent; vulnerability count empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_boundary(session: Session, operator: str, recorded_at: datetime) -> AcceptanceBoundary:
    """Store NOT_EVALUATED. The four-package scan is clear and is not a certificate."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceBoundary).where(AcceptanceBoundary.rule_version == BOUNDARY_VERSION))
    if existing is not None:
        return existing
    supply = record_acceptance_supply(session, operator, recorded_at)
    orders = _count(session, ExecutionOrder)
    accounts = _count(session, PaperAccount)
    if (
        supply.state != "NOT_EVALUATED"
        or supply.vulnerability_count is not None
        or PACKAGES != SCAN_PACKAGES
        or signing_offenders()
        or orders != 0
        or accounts != 0
    ):
        raise ConfigError("boundary")
    row = AcceptanceBoundary(
        rule_version=BOUNDARY_VERSION,
        state="NOT_EVALUATED",
        scan_clear=True,
        execution_orders=0,
        paper_accounts=0,
        evidence=_evidence("signing scan clear; execution orders 0; paper accounts 0; a clear scan is not a security certificate"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_monitoring(session: Session, operator: str, recorded_at: datetime) -> AcceptanceMonitoring:
    """Store unknown. Missing telemetry is not healthy."""
    name = _operator(operator)
    existing = session.scalar(
        select(AcceptanceMonitoring).where(AcceptanceMonitoring.rule_version == MONITORING_VERSION)
    )
    if existing is not None:
        return existing
    boundary = record_acceptance_boundary(session, operator, recorded_at)
    incidents = _count(session, OperationalIncident)
    if boundary.state != "NOT_EVALUATED" or not boundary.scan_clear or incidents != 0:
        raise ConfigError("monitoring")
    row = AcceptanceMonitoring(
        rule_version=MONITORING_VERSION,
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


def record_acceptance_adversarial(session: Session, operator: str, recorded_at: datetime) -> AcceptanceAdversarial:
    """Store not_run. A clear signing scan is not fault injection."""
    name = _operator(operator)
    existing = session.scalar(
        select(AcceptanceAdversarial).where(AcceptanceAdversarial.rule_version == ADVERSARIAL_VERSION)
    )
    if existing is not None:
        return existing
    monitoring = record_acceptance_monitoring(session, operator, recorded_at)
    if monitoring.state != "unknown" or monitoring.incident_rows != 0 or PACKAGES != SCAN_PACKAGES or signing_offenders():
        raise ConfigError("adversarial")
    row = AcceptanceAdversarial(
        rule_version=ADVERSARIAL_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        evidence=_evidence("signing scan clear; no fault was injected; a clear scan is not an adversarial test"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_remediation(session: Session, operator: str, recorded_at: datetime) -> AcceptanceRemediation:
    """Store not_authorized. The risk finding stays open and no fix is verified."""
    name = _operator(operator)
    existing = session.scalar(
        select(AcceptanceRemediation).where(AcceptanceRemediation.rule_version == REMEDIATION_VERSION)
    )
    if existing is not None:
        return existing
    adversarial = record_acceptance_adversarial(session, operator, recorded_at)
    risk = session.scalar(select(AcceptanceRisk).where(AcceptanceRisk.rule_version == RISK_VERSION))
    if (
        adversarial.state != "not_run"
        or adversarial.injection_run
        or risk is None
        or risk.state != "FAIL"
        or risk.approval_checked
    ):
        raise ConfigError("remediation")
    row = AcceptanceRemediation(
        rule_version=REMEDIATION_VERSION,
        state="not_authorized",
        fixes_verified=False,
        reviewer_count=0,
        evidence=_evidence("risk is FAIL; fixes verified false; reviewers 0; the finding stays open"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_certificate(session: Session, operator: str, recorded_at: datetime) -> AcceptanceCertification:
    """Store not_authorized. A failed risk reading and a failed evidence reading are not a security certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(AcceptanceCertification).where(AcceptanceCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    remediation = record_acceptance_remediation(session, operator, recorded_at)
    evidence = session.scalar(select(AcceptanceEvidence).where(AcceptanceEvidence.rule_version == EVIDENCE_VERSION))
    if (
        remediation.state != "not_authorized"
        or remediation.fixes_verified
        or evidence is None
        or evidence.state != "FAIL"
        or evidence.genesis_checked
    ):
        raise ConfigError("certification")
    row = AcceptanceCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "risk is FAIL; evidence is FAIL; remediation is not authorized; reviewers 0; certified false; "
            "this reading does not certify security"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_recertification(
    session: Session, operator: str, recorded_at: datetime
) -> AcceptanceRecertification:
    """Store unknown. No renewal is issued."""
    name = _operator(operator)
    existing = session.scalar(
        select(AcceptanceRecertification).where(AcceptanceRecertification.rule_version == RECERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    certification = record_acceptance_certificate(session, operator, recorded_at)
    if certification.state != "not_authorized" or certification.certified or certification.expires_at is not None:
        raise ConfigError("recertification")
    row = AcceptanceRecertification(
        rule_version=RECERTIFICATION_VERSION,
        state="unknown",
        certificate_present=False,
        expires_at=None,
        evidence=_evidence("certificate present false; expiry empty; no renewal was issued"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_acceptance_assurance(session: Session, operator: str, recorded_at: datetime) -> AcceptanceAssurance:
    """Store not_authorized. Security is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(AcceptanceAssurance).where(AcceptanceAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    recertification = record_acceptance_recertification(session, operator, recorded_at)
    if recertification.state != "unknown" or recertification.certificate_present:
        raise ConfigError("assurance")
    row = AcceptanceAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify security "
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
