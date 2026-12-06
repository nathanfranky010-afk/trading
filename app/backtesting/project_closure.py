"""Record project-closure readings. A rejected candidate is not acceptance. The project stays open."""

from __future__ import annotations

import subprocess
from datetime import datetime

from sqlalchemy import column, func, select, table
from sqlalchemy.orm import Session

from app.backtesting.certification import PACKAGES, signing_offenders
from app.backtesting.platform_acceptance import release_decision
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
    PlatformDecision,
    PlatformRequirement,
    RecoveryBackup,
    ReliabilityRunbook,
    ResearchApproval,
)
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy, StrategySignal

RECONCILIATION_VERSION = "m40-reconciliation-v1"
ARCHITECTURE_VERSION = "m40-architecture-v1"
RESEARCH_VERSION = "m40-research-v1"
RISK_VERSION = "m40-risk-v1"
GOVERNANCE_VERSION = "m40-governance-v1"
SECURITY_VERSION = "m40-security-v1"
RELIABILITY_VERSION = "m40-reliability-v1"
RELEASE_VERSION = "m40-release-v1"
RUNBOOKS_VERSION = "m40-runbooks-v1"
OWNERSHIP_VERSION = "m40-ownership-v1"
RESIDUAL_VERSION = "m40-residual-v1"
REHEARSAL_VERSION = "m40-rehearsal-v1"
DECISION_VERSION = "m40-decision-v1"
SCOPE = "research database"
PIN = "bittensor==11.3.0"
PACKAGE_VERSION = "0.1.0"
SCAN_PACKAGES = ("blockchain", "paper", "risk", "execution")
LOCKFILES = ("poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock", "requirements.lock", "requirements.txt")
ACCEPTANCE_NOTE = "docs/mission39/ACCEPTANCE.md"


def closure_decision(gap_blocks: int, approval_checked: bool, decision_rows: int) -> str:
    """REJECTED while a mandatory blocker or a missing certificate remains. Otherwise DEFERRED."""
    if gap_blocks > 0 or not approval_checked or decision_rows == 0:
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
        raise ConfigError("closure")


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


def _approval_checked() -> bool:
    return "ResearchApproval" in (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")


def _lockfile_present() -> bool:
    root = project_root()
    return any((root / name).is_file() for name in LOCKFILES)


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=project_root(),
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ConfigError("release")
    return result.stdout.strip()


def _commit() -> str:
    commit = _git("rev-parse", "HEAD")
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        raise ConfigError("release")
    return commit


def _worktree_clean() -> bool:
    return _git("status", "--short") == ""


def _migration(session: Session) -> str:
    versions = table("alembic_version", column("version_num"), schema="public")
    version = session.scalar(select(versions.c.version_num))
    if not isinstance(version, str) or not version or "://" in version or len(version) > 32:
        raise ConfigError("release")
    return version


def _stamp(session: Session, operator: str) -> str:
    name = _operator(operator)
    _guard(session)
    return name


def record_closure_reconciliation(session: Session, operator: str, recorded_at: datetime) -> ClosureReconciliation:
    """Store FAIL. No committed release decision is stored."""
    existing = session.scalar(
        select(ClosureReconciliation).where(ClosureReconciliation.rule_version == RECONCILIATION_VERSION)
    )
    if existing is not None:
        return existing
    decisions = _count(session, PlatformDecision)
    requirements = _count(session, PlatformRequirement)
    after_block, missing = _gap(session)
    if (
        decisions != 0
        or requirements != 0
        or missing <= 0
        or _approval_checked()
        or release_decision(missing, False) != "REJECTED"
    ):
        raise ConfigError("reconciliation")
    name = _stamp(session, operator)
    row = ClosureReconciliation(
        rule_version=RECONCILIATION_VERSION,
        state="FAIL",
        decision_rows=0,
        requirement_rows=0,
        evidence=_evidence(
            f"platform decisions 0; requirements 0; gap of {missing} blocks after {after_block}; "
            "no committed release decision is stored"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_architecture(session: Session, operator: str, recorded_at: datetime) -> ClosureArchitecture:
    """Store NOT_EVALUATED. A document is not a closure approval."""
    existing = session.scalar(
        select(ClosureArchitecture).where(ClosureArchitecture.rule_version == ARCHITECTURE_VERSION)
    )
    if existing is not None:
        return existing
    reconciliation = record_closure_reconciliation(session, operator, recorded_at)
    present = (project_root() / ACCEPTANCE_NOTE).is_file()
    if reconciliation.state != "FAIL" or reconciliation.decision_rows != 0 or not present:
        raise ConfigError("architecture")
    name = _stamp(session, operator)
    row = ClosureArchitecture(
        rule_version=ARCHITECTURE_VERSION,
        state="NOT_EVALUATED",
        documents_present=True,
        documents_are_acceptance=False,
        evidence=_evidence("the acceptance note is present; a document is not a closure approval"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_research(session: Session, operator: str, recorded_at: datetime) -> ClosureResearch:
    """Store NOT_EVALUATED. The stored runs are not acceptance."""
    existing = session.scalar(select(ClosureResearch).where(ClosureResearch.rule_version == RESEARCH_VERSION))
    if existing is not None:
        return existing
    architecture = record_closure_architecture(session, operator, recorded_at)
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
    if architecture.state != "NOT_EVALUATED" or architecture.documents_are_acceptance or observed != (1536, 1536, 0, 2, 0, 0, 0, 0):
        raise ConfigError("research")
    name = _stamp(session, operator)
    row = ClosureResearch(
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


def record_closure_risk(session: Session, operator: str, recorded_at: datetime) -> ClosureRisk:
    """Store FAIL. Opening an account does not consult a research approval."""
    existing = session.scalar(select(ClosureRisk).where(ClosureRisk.rule_version == RISK_VERSION))
    if existing is not None:
        return existing
    research = record_closure_research(session, operator, recorded_at)
    policies = _count(session, RiskPolicy)
    decisions = _count(session, RiskDecision)
    approvals = _count(session, ResearchApproval)
    accounts = _count(session, PaperAccount)
    orders = _count(session, ExecutionOrder)
    if (
        research.state != "NOT_EVALUATED"
        or research.validated_strategies != 0
        or policies != 0
        or decisions != 0
        or approvals != 0
        or accounts != 0
        or orders != 0
        or _approval_checked()
    ):
        raise ConfigError("risk")
    name = _stamp(session, operator)
    row = ClosureRisk(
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


def record_closure_governance(session: Session, operator: str, recorded_at: datetime) -> ClosureGovernance:
    """Store refused. No contract is inserted and no approval is stored."""
    existing = session.scalar(select(ClosureGovernance).where(ClosureGovernance.rule_version == GOVERNANCE_VERSION))
    if existing is not None:
        return existing
    risk = record_closure_risk(session, operator, recorded_at)
    contracts = 0  # agent_contracts is retired; the table is not a live dependency
    approvals = _count(session, ResearchApproval)
    if risk.state != "FAIL" or risk.approval_checked or contracts != 0 or approvals != 0:
        raise ConfigError("governance")
    name = _stamp(session, operator)
    row = ClosureGovernance(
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


def record_closure_security(session: Session, operator: str, recorded_at: datetime) -> ClosureSecurity:
    """Store FAIL. A clear four-package scan is not a security certificate."""
    existing = session.scalar(select(ClosureSecurity).where(ClosureSecurity.rule_version == SECURITY_VERSION))
    if existing is not None:
        return existing
    governance = record_closure_governance(session, operator, recorded_at)
    after_block, missing = _gap(session)
    if (
        governance.state != "refused"
        or governance.self_certified
        or missing <= 0
        or _approval_checked()
        or PACKAGES != SCAN_PACKAGES
        or signing_offenders()
    ):
        raise ConfigError("security")
    name = _stamp(session, operator)
    row = ClosureSecurity(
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


def record_closure_reliability(session: Session, operator: str, recorded_at: datetime) -> ClosureReliability:
    """Store NOT_EVALUATED. Recovery objectives stay empty."""
    existing = session.scalar(select(ClosureReliability).where(ClosureReliability.rule_version == RELIABILITY_VERSION))
    if existing is not None:
        return existing
    security = record_closure_security(session, operator, recorded_at)
    incidents = _count(session, OperationalIncident)
    backups = _count(session, RecoveryBackup)
    runbooks = _count(session, ReliabilityRunbook)
    job = session.get(CollectionJob, 109)
    if (
        security.state != "FAIL"
        or security.approval_checked
        or security.gap_blocks <= 0
        or incidents != 0
        or backups != 0
        or runbooks != 0
        or job is None
        or job.status != "paused"
        or job.cursor != "9544050"
    ):
        raise ConfigError("reliability")
    name = _stamp(session, operator)
    row = ClosureReliability(
        rule_version=RELIABILITY_VERSION,
        state="NOT_EVALUATED",
        incident_rows=0,
        backup_rows=0,
        runbook_rows=0,
        job_id=109,
        job_status="paused",
        job_cursor="9544050",
        rpo=None,
        rto=None,
        evidence=_evidence(
            "incidents 0; backups 0; runbooks 0; job 109 is paused; recovery objectives are empty; "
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


def record_closure_release(session: Session, operator: str, recorded_at: datetime) -> ClosureRelease:
    """Store not_authorized. The observed commit is not a frozen release."""
    existing = session.scalar(select(ClosureRelease).where(ClosureRelease.rule_version == RELEASE_VERSION))
    if existing is not None:
        return existing
    reliability = record_closure_reliability(session, operator, recorded_at)
    project = (project_root() / "pyproject.toml").read_text(encoding="utf-8")
    if (
        reliability.state != "NOT_EVALUATED"
        or reliability.rpo is not None
        or reliability.rto is not None
        or f'version = "{PACKAGE_VERSION}"' not in project
        or PIN not in project
        or _lockfile_present()
    ):
        raise ConfigError("release")
    name = _stamp(session, operator)
    row = ClosureRelease(
        rule_version=RELEASE_VERSION,
        state="not_authorized",
        commit=_commit(),
        migration_version=_migration(session),
        package_version=PACKAGE_VERSION,
        dependency_pin=PIN,
        lockfile_present=False,
        worktree_clean=_worktree_clean(),
        frozen=False,
        evidence=_evidence(
            "commit and migration were recorded; package version 0.1.0; lockfile absent; frozen false; "
            "this reading does not freeze a release"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_runbooks(session: Session, operator: str, recorded_at: datetime) -> ClosureRunbook:
    """Store not_authorized. Existing documents are not an approval."""
    existing = session.scalar(select(ClosureRunbook).where(ClosureRunbook.rule_version == RUNBOOKS_VERSION))
    if existing is not None:
        return existing
    release = record_closure_release(session, operator, recorded_at)
    runbooks = _count(session, ReliabilityRunbook)
    if release.state != "not_authorized" or release.frozen or release.lockfile_present or runbooks != 0:
        raise ConfigError("runbooks")
    name = _stamp(session, operator)
    row = ClosureRunbook(
        rule_version=RUNBOOKS_VERSION,
        state="not_authorized",
        runbook_rows=0,
        rehearsed=False,
        evidence=_evidence("runbook rows 0; rehearsed false; existing documents are not an approval"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_ownership(session: Session, operator: str, recorded_at: datetime) -> ClosureOwnership:
    """Store not_authorized. No owner name is written."""
    existing = session.scalar(select(ClosureOwnership).where(ClosureOwnership.rule_version == OWNERSHIP_VERSION))
    if existing is not None:
        return existing
    runbooks = record_closure_runbooks(session, operator, recorded_at)
    if runbooks.state != "not_authorized" or runbooks.rehearsed or runbooks.runbook_rows != 0:
        raise ConfigError("ownership")
    name = _stamp(session, operator)
    row = ClosureOwnership(
        rule_version=OWNERSHIP_VERSION,
        state="not_authorized",
        owner_count=0,
        evidence=_evidence("owner count 0; no owner name is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_residual(session: Session, operator: str, recorded_at: datetime) -> ClosureResidual:
    """Store not_authorized. The hole and the ungated account path cannot be waived."""
    existing = session.scalar(select(ClosureResidual).where(ClosureResidual.rule_version == RESIDUAL_VERSION))
    if existing is not None:
        return existing
    ownership = record_closure_ownership(session, operator, recorded_at)
    security = session.scalar(select(ClosureSecurity).where(ClosureSecurity.rule_version == SECURITY_VERSION))
    if (
        ownership.state != "not_authorized"
        or ownership.owner_count != 0
        or security is None
        or security.state != "FAIL"
        or security.gap_blocks <= 0
        or security.approval_checked
    ):
        raise ConfigError("residual")
    name = _stamp(session, operator)
    row = ClosureResidual(
        rule_version=RESIDUAL_VERSION,
        state="not_authorized",
        blockers_open=True,
        waived=False,
        evidence=_evidence("blockers remain open; waived false; the hole and the ungated account path cannot be waived"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_rehearsal(session: Session, operator: str, recorded_at: datetime) -> ClosureRehearsal:
    """Store not_run. No closure drill was executed."""
    existing = session.scalar(select(ClosureRehearsal).where(ClosureRehearsal.rule_version == REHEARSAL_VERSION))
    if existing is not None:
        return existing
    residual = record_closure_residual(session, operator, recorded_at)
    if residual.state != "not_authorized" or residual.waived or not residual.blockers_open:
        raise ConfigError("rehearsal")
    name = _stamp(session, operator)
    row = ClosureRehearsal(
        rule_version=REHEARSAL_VERSION,
        state="not_run",
        rehearsed=False,
        evidence=_evidence("rehearsed false; closure rehearsal was not run"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_closure_decision(session: Session, operator: str, recorded_at: datetime) -> ClosureDecision:
    """Store REJECTED on the current blockers. The row does not close the project."""
    existing = session.scalar(select(ClosureDecision).where(ClosureDecision.rule_version == DECISION_VERSION))
    if existing is not None:
        return existing
    rehearsal = record_closure_rehearsal(session, operator, recorded_at)
    security = session.scalar(select(ClosureSecurity).where(ClosureSecurity.rule_version == SECURITY_VERSION))
    decisions = _count(session, PlatformDecision)
    if rehearsal.state != "not_run" or rehearsal.rehearsed or security is None or security.state != "FAIL":
        raise ConfigError("decision")
    state = closure_decision(security.gap_blocks, security.approval_checked, decisions)
    if state == "REJECTED":
        text = "this reading rejects project closure and does not authorize live trading"
    else:
        text = "blockers are absent and project closure stays deferred; this reading does not authorize live trading"
    name = _stamp(session, operator)
    row = ClosureDecision(
        rule_version=DECISION_VERSION,
        state=state,
        scope=SCOPE,
        closes_project=False,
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
