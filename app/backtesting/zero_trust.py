"""Record zero-trust readings. A clear scan is not a certification."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import column, func, select, table
from sqlalchemy.orm import Session

from app.api.auth_web import ADMIN_PATHS
from app.backtesting.certification import signing_offenders
from app.backtesting.lifecycle import reactivate
from app.blockchain.runtimes import PROFILES, SPEC_NAME
from app.config.loader import project_root
from app.config.settings import AuthSettings
from app.core.errors import ConfigError
from app.database.models import Block, CollectionJob, OperationalIncident
from app.database.models.auth import ROLES, User
from app.database.models.btbs import (
    AgentContract,
    SecurityAgent,
    SecurityAssurance,
    SecurityData,
    SecurityControl,
    SecurityIdentity,
    SecurityIsolation,
    SecurityMonitoring,
    SecurityRpc,
    SecuritySecret,
    SecurityTest,
    SecuritySupply,
    SecurityThreat,
    TelemetrySecurity,
    RecoverySecurity,
)
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy

THREAT_VERSION = "m28-threat-v1"
IDENTITY_VERSION = "m28-identity-v1"
ISOLATION_VERSION = "m28-isolation-v1"
SECRET_VERSION = "m28-secrets-v1"
SUPPLY_VERSION = "m28-supply-v1"
AGENT_VERSION = "m28-agent-v1"
DATA_VERSION = "m28-data-v1"
RPC_VERSION = "m28-rpc-v1"
CONTROL_VERSION = "m28-governance-v1"
MONITORING_VERSION = "m28-monitoring-v1"
TESTING_VERSION = "m28-testing-v1"
ASSURANCE_VERSION = "m28-assurance-v1"
JOB_ID = 109
WRITER_PRIVILEGES = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})
LOCKFILES = ("poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock", "requirements.txt")
PLANES = ("btis", "btss", "btbs", "btrs", "btps", "btes")


def _operator(operator: str) -> str:
    if not operator.strip():
        raise ConfigError("operator")
    return operator.strip()


def _guard(session: Session) -> tuple[tuple[tuple[int, str], ...], int]:
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0 or any(status == "VALIDATED" for _, status in before):
        raise ConfigError("security")
    return before, accounts


def _unchanged(session: Session, before: tuple[tuple[int, str], ...]) -> None:
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != before or accounts != 0:
        raise ConfigError("security")


def _gap(session: Session) -> tuple[int, int, int]:
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    if len(gaps) != 1:
        raise ConfigError("gap")
    after_block, missing = gaps[0]
    return len(blocks), after_block, missing


def record_threat(session: Session, operator: str, recorded_at: datetime) -> SecurityThreat:
    """Store NOT_EVALUATED. Likelihood and impact stay empty."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityThreat).where(SecurityThreat.rule_version == THREAT_VERSION))
    if existing is not None:
        return existing
    before, _accounts = _guard(session)
    count, after_block, missing = _gap(session)
    row = SecurityThreat(
        rule_version=THREAT_VERSION,
        state="NOT_EVALUATED",
        block_count=count,
        gap_after_block=after_block,
        gap_blocks=missing,
        paper_accounts=0,
        likelihood=None,
        impact=None,
        evidence=(
            f"stored blocks {count}; gap of {missing} blocks after {after_block}; "
            "paper accounts 0; likelihood empty; impact empty"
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


def record_identity(session: Session, operator: str, recorded_at: datetime) -> SecurityIdentity:
    """Store not_authorized. No workload identity is granted."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityIdentity).where(SecurityIdentity.rule_version == IDENTITY_VERSION))
    if existing is not None:
        return existing
    threat = record_threat(session, operator, recorded_at)
    roles = tuple(session.scalars(select(User.role).order_by(User.id)))
    admins = sum(role == "admin" for role in roles)
    viewers = sum(role == "viewer" for role in roles)
    if threat.state != "NOT_EVALUATED" or set(ROLES) != {"viewer", "admin"} or any(role not in ROLES for role in roles):
        raise ConfigError("identity")
    row = SecurityIdentity(
        rule_version=IDENTITY_VERSION,
        state="not_authorized",
        workload_identities=0,
        admin_users=admins,
        viewer_users=viewers,
        tools_granted=False,
        permission_expiry=None,
        evidence=(
            f"roles viewer and admin; admin users {admins}; viewer users {viewers}; "
            "workload identities 0; permission expiry empty; no tool was granted"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_isolation(session: Session, operator: str, recorded_at: datetime) -> SecurityIsolation:
    """Store NOT_EVALUATED. Schema names are not a network policy."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityIsolation).where(SecurityIsolation.rule_version == ISOLATION_VERSION))
    if existing is not None:
        return existing
    identity = record_identity(session, operator, recorded_at)
    namespaces = table("pg_namespace", column("nspname"))
    present = set(session.scalars(select(namespaces.c.nspname)))
    if identity.state != "not_authorized" or identity.tools_granted or "btas" in present or any(plane not in present for plane in PLANES):
        raise ConfigError("isolation")
    row = SecurityIsolation(
        rule_version=ISOLATION_VERSION,
        state="NOT_EVALUATED",
        network_policy=None,
        execution_granted=False,
        btas_schema=False,
        evidence="schemas btis, btss, btbs, btrs, btps, btes are present; btas schema is absent; network policy empty; execution was not granted",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_secrets(session: Session, operator: str, recorded_at: datetime) -> SecuritySecret:
    """Store unverified. No secret value is read or stored."""
    name = _operator(operator)
    existing = session.scalar(select(SecuritySecret).where(SecuritySecret.rule_version == SECRET_VERSION))
    if existing is not None:
        return existing
    isolation = record_isolation(session, operator, recorded_at)
    root = project_root()
    loader = (root / "app" / "config" / "loader.py").read_text(encoding="utf-8")
    redaction = (root / "app" / "core" / "redaction.py").read_text(encoding="utf-8")
    if isolation.state != "NOT_EVALUATED" or "put secrets in the environment" not in loader or "def redact" not in redaction:
        raise ConfigError("secrets")
    row = SecuritySecret(
        rule_version=SECRET_VERSION,
        state="unverified",
        secret_values_stored=0,
        yaml_rejects_secrets=True,
        log_redaction=True,
        evidence="yaml rejects secret-named keys; log redaction is present; no secret value is stored",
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


def record_supply(session: Session, operator: str, recorded_at: datetime) -> SecuritySupply:
    """Store NOT_EVALUATED. The bittensor pin is not a vulnerability scan."""
    name = _operator(operator)
    existing = session.scalar(select(SecuritySupply).where(SecuritySupply.rule_version == SUPPLY_VERSION))
    if existing is not None:
        return existing
    secrets = record_secrets(session, operator, recorded_at)
    root = project_root()
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    lockfile = any((root / name).exists() for name in LOCKFILES)
    sbom = (root / "sbom.json").exists() or (root / "sbom.cdx.json").exists()
    workflows = root / ".github" / "workflows"
    if secrets.state != "unverified" or "bittensor==11.3.0" not in project or lockfile or sbom or workflows.exists():
        raise ConfigError("supply")
    row = SecuritySupply(
        rule_version=SUPPLY_VERSION,
        state="NOT_EVALUATED",
        bittensor_pin="11.3.0",
        lockfile_present=False,
        sbom_present=False,
        vulnerability_count=None,
        scan_claimed=False,
        evidence="bittensor pin 11.3.0; lockfile absent; sbom absent; vulnerability count empty; a pin is not a scan",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_agent_security(session: Session, operator: str, recorded_at: datetime) -> SecurityAgent:
    """Store refused. Untrusted text does not grant a tool."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityAgent).where(SecurityAgent.rule_version == AGENT_VERSION))
    if existing is not None:
        return existing
    supply = record_supply(session, operator, recorded_at)
    contracts = int(session.scalar(select(func.count()).select_from(AgentContract)) or 0)
    granted = int(
        session.scalar(select(func.count()).select_from(AgentContract).where(AgentContract.tools_granted.is_(True))) or 0
    )
    if supply.state != "NOT_EVALUATED" or contracts != 0 or granted != 0:
        raise ConfigError("agent")
    row = SecurityAgent(
        rule_version=AGENT_VERSION,
        state="refused",
        contracts=0,
        tools_granted=False,
        injection_changes_authority=False,
        evidence="agent contracts 0; no tool was granted; untrusted text does not change authority",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_data_security(session: Session, operator: str, recorded_at: datetime) -> SecurityData:
    """Store NOT_EVALUATED. Writer DML on auth users is recorded and not changed."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityData).where(SecurityData.rule_version == DATA_VERSION))
    if existing is not None:
        return existing
    agent = record_agent_security(session, operator, recorded_at)
    grants = table(
        "role_table_grants",
        column("grantee"),
        column("table_schema"),
        column("table_name"),
        column("privilege_type"),
        schema="information_schema",
    )
    found = set(
        session.scalars(
            select(grants.c.privilege_type).where(
                grants.c.grantee == "btis_writer",
                grants.c.table_schema == "auth",
                grants.c.table_name == "users",
            )
        )
    )
    policy = AuthSettings()
    if (
        agent.state != "refused"
        or not WRITER_PRIVILEGES <= found
        or ADMIN_PATHS != ("/docs", "/redoc", "/openapi.json", "/admin")
        or policy.login_attempts != 5
        or policy.lockout_minutes != 15
        or policy.session_hours != 12
        or policy.token_days != 90
        or policy.secure_cookie
    ):
        raise ConfigError("data")
    row = SecurityData(
        rule_version=DATA_VERSION,
        state="NOT_EVALUATED",
        object_authorization=False,
        tamper_evidence=False,
        writer_dml=True,
        login_attempts=5,
        lockout_minutes=15,
        session_hours=12,
        token_days=90,
        secure_cookie=False,
        evidence=(
            "admin paths /docs /redoc /openapi.json /admin; "
            "btis_writer has select insert update delete on auth users; "
            "object authorization absent; tamper evidence absent; "
            "login attempts 5; lockout minutes 15; session hours 12; token days 90; secure cookie false"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_rpc(session: Session, operator: str, recorded_at: datetime) -> SecurityRpc:
    """Store FAIL. Supported specs stay 491, 492, and 493. Genesis is not checked."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityRpc).where(SecurityRpc.rule_version == RPC_VERSION))
    if existing is not None:
        return existing
    data = record_data_security(session, operator, recorded_at)
    _count, after_block, missing = _gap(session)
    unsupported = int(session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0)
    jobs = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    profiles = set(PROFILES)
    if (
        data.state != "NOT_EVALUATED"
        or profiles != {491, 492, 493}
        or SPEC_NAME != "node-subtensor"
        or any(profile.spec_name != SPEC_NAME for profile in PROFILES.values())
        or unsupported != 0
        or missing <= 0
        or jobs != 1
        or job is None
        or job.status != "paused"
        or not cursor
    ):
        raise ConfigError("rpc")
    evidence = (
        f"supported specs 491, 492, 493; spec name {SPEC_NAME}; "
        f"gap of {missing} blocks after {after_block}; spec 494 blocks 0; "
        f"genesis was not checked; job {JOB_ID} stays paused at cursor {cursor}"
    )
    if "://" in evidence:
        raise ConfigError("evidence")
    row = SecurityRpc(
        rule_version=RPC_VERSION,
        state="FAIL",
        supported_specs="491,492,493",
        spec_name=SPEC_NAME,
        gap_after_block=after_block,
        gap_blocks=missing,
        spec_494_blocks=0,
        genesis_checked=False,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=evidence,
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


def record_control(session: Session, operator: str, recorded_at: datetime) -> SecurityControl:
    """Store not_authorized. Reactivation requires approval. No account is opened."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityControl).where(SecurityControl.rule_version == CONTROL_VERSION))
    if existing is not None:
        return existing
    rpc = record_rpc(session, operator, recorded_at)
    decisions = int(session.scalar(select(func.count()).select_from(RiskDecision)) or 0)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    source = (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")
    gated = "ResearchApproval" in source
    if rpc.state != "FAIL" or decisions != 0 or accounts != 0 or gated:
        raise ConfigError("control")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        if "approval" not in str(exc):
            raise
    else:
        raise ConfigError("control")
    row = SecurityControl(
        rule_version=CONTROL_VERSION,
        state="not_authorized",
        risk_decisions=0,
        paper_accounts=0,
        reactivation_refused=True,
        account_gated=False,
        evidence="risk decisions 0; paper accounts 0; reactivation requires approval; no account was opened",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_security_monitoring(session: Session, operator: str, recorded_at: datetime) -> SecurityMonitoring:
    """Store unknown. Missing incidents stay empty. Severity stays empty."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityMonitoring).where(SecurityMonitoring.rule_version == MONITORING_VERSION))
    if existing is not None:
        return existing
    control = record_control(session, operator, recorded_at)
    incidents = int(session.scalar(select(func.count()).select_from(OperationalIncident)) or 0)
    telemetry = int(session.scalar(select(func.count()).select_from(TelemetrySecurity)) or 0)
    recovery = int(session.scalar(select(func.count()).select_from(RecoverySecurity)) or 0)
    if control.state != "not_authorized" or incidents != 0 or telemetry != 0 or recovery != 0:
        raise ConfigError("monitoring")
    row = SecurityMonitoring(
        rule_version=MONITORING_VERSION,
        state="unknown",
        incidents=0,
        telemetry_security=0,
        recovery_security=0,
        severity=None,
        evidence="operational incidents 0; telemetry security 0; recovery security 0; severity empty",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_adversarial(session: Session, operator: str, recorded_at: datetime) -> SecurityTest:
    """Store not_run. A clear signing scan is not a completed adversarial test."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityTest).where(SecurityTest.rule_version == TESTING_VERSION))
    if existing is not None:
        return existing
    monitoring = record_security_monitoring(session, operator, recorded_at)
    offenders = signing_offenders()
    if monitoring.state != "unknown" or offenders:
        raise ConfigError("testing")
    row = SecurityTest(
        rule_version=TESTING_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        test_executed=False,
        evidence="signing scan clear; injection was not run; a clear scan is not a completed adversarial test",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_assurance(session: Session, operator: str, recorded_at: datetime) -> SecurityAssurance:
    """Store not_authorized. The research database is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(SecurityAssurance).where(SecurityAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    testing = record_adversarial(session, operator, recorded_at)
    if testing.state != "not_run" or testing.test_executed:
        raise ConfigError("assurance")
    row = SecurityAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope="research database",
        certified=False,
        authorizes_live=False,
        evidence="scope is the research database; certified false; this reading does not authorize live trading",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "CERTIFIED" in row.evidence:
        raise ConfigError("assurance")
    session.add(row)
    session.flush()
    return row
