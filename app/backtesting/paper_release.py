"""Record one paper release request. No package is built."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES
from app.backtesting.certification import (
    certify_chain,
    certify_experiment,
    certify_freshness,
    certify_latency,
    certify_math,
    certify_recovery,
    certify_security,
    certify_trace,
    decide,
    register,
    signing_offenders,
)
from app.backtesting.lifecycle import reactivate
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob, RuntimeUpgrade
from app.database.models.btbs import (
    BacktestRun,
    CertificationRequirement,
    CertificationResult,
    PaperRelease,
    PaperReleaseApproval,
    PaperReleaseEvidence,
    PaperReleasePreflight,
    PaperReleaseShadow,
    PaperReleaseCanary,
    PaperReleaseActivation,
    PaperReleaseValidation,
    PaperReleaseSuspension,
    PaperReleaseLifecycle,
    PaperReleaseReliability,
    PaperReleaseSecurity,
    ResearchCampaign,
    ResearchDataset,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy, StrategyVersion

RULE_VERSION = "m22-release-v1"
EVIDENCE_VERSION = "m22-evidence-v1"
APPROVAL_VERSION = "m22-approval-v1"
PREFLIGHT_VERSION = "m22-preflight-v1"
SHADOW_VERSION = "m22-shadow-v1"
CANARY_VERSION = "m22-canary-v1"
ACTIVATION_VERSION = "m22-activation-v1"
VALIDATION_VERSION = "m22-validation-v1"
SUSPENSION_VERSION = "m22-suspension-v1"
LIFECYCLE_VERSION = "m22-lifecycle-v1"
RELIABILITY_VERSION = "m22-reliability-v1"
SECURITY_VERSION = "m22-security-v1"
UNWRITTEN = "DRAFT,PACKAGED,VERIFIED,APPROVED,SHADOW,CANARY,ACTIVE_PAPER,SUSPENDED,ROLLED_BACK,REVOKED,EXPIRED"
JOB_ID = 109


def record_release(session: Session, operator: str, recorded_at: datetime) -> PaperRelease:
    """Store REJECTED. Capital stays empty and no account is opened."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperRelease).where(PaperRelease.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    if not hashes or any(code_hash != "0" for code_hash in hashes):
        raise ConfigError("strategy")
    campaigns = int(session.scalar(select(func.count()).select_from(ResearchCampaign)) or 0)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if campaigns != 0:
        raise ConfigError("campaign")
    if accounts != 0:
        raise ConfigError("account")
    fingerprint = _fingerprint()
    row = PaperRelease(
        rule_version=RULE_VERSION,
        state="REJECTED",
        packaged=False,
        source_revision=None,
        code_hash_status="unverifiable",
        version_rows=len(hashes),
        campaign_rows=0,
        governance_present=False,
        virtual_capital_rao=None,
        exposure_rao=None,
        fingerprint=fingerprint,
        evidence=(
            f"version rows {len(hashes)}; code hashes are 0; code hash unverifiable; research campaigns 0; "
            "btbs.governance_versions is absent; no package was built; virtual capital empty; exposure empty; "
            f"fingerprint {fingerprint}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if again != hashes or accounts_after != 0:
        raise ConfigError("strategy")
    return row


def record_evidence(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseEvidence:
    """Store ineligible. The holdout is not searched and run 82 is not deployment evidence."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleaseEvidence).where(PaperReleaseEvidence.rule_version == EVIDENCE_VERSION))
    if existing is not None:
        return existing
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    stored = session.get(BacktestRun, 82)
    if accepted != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("evidence")
    net = int(stored.net_pnl_rao)
    row = PaperReleaseEvidence(
        rule_version=EVIDENCE_VERSION,
        state="ineligible",
        accepted_datasets=0,
        holdout_searched=False,
        cross_subnet=False,
        significance=None,
        copied_run_id=None,
        test_pnl_rao=None,
        evidence=(
            "accepted datasets 0; holdout not searched; cross_subnet false; no significance is stored; "
            "run 82 is not deployment evidence"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    if again is None or int(again.net_pnl_rao) != net:
        raise ConfigError("evidence")
    return row


def record_approval(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseApproval:
    """Store refused. Governance is absent and research does not approve its own release."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleaseApproval).where(PaperReleaseApproval.rule_version == APPROVAL_VERSION))
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    approvals = int(session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0:
        raise ConfigError("account")
    prior = {row.id: row.state for row in session.scalars(select(CertificationResult))}
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("approval")
    register(session, operator, recorded_at)
    certify_chain(session, operator, recorded_at)
    certify_math(session, operator, recorded_at)
    certify_trace(session, operator, recorded_at)
    certify_recovery(session, operator, recorded_at)
    certify_freshness(session, operator, recorded_at)
    certify_security(session, operator, recorded_at)
    certify_latency(session, operator, recorded_at)
    certify_experiment(session, operator, recorded_at)
    decision = decide(session, operator, recorded_at)
    if decision.state != "FAIL" or decision.execution_enabled or "://" in decision.evidence:
        raise ConfigError("certification")
    for row in session.scalars(select(CertificationResult)):
        if row.id in prior and prior[row.id] != row.state:
            raise ConfigError("certification")
    stored = PaperReleaseApproval(
        rule_version=APPROVAL_VERSION,
        decision_id=decision.id,
        state="refused",
        governance_present=False,
        activated=False,
        approving_decisions=approvals,
        evidence=(
            f"{decision.evidence}; btbs.governance_versions is absent; reactivate raises approval; "
            f"approving decisions {approvals}; research does not approve its own release"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(stored)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    approvals_after = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != before or any(status == "VALIDATED" for _, status in after) or approvals_after != approvals or accounts_after != 0:
        raise ConfigError("strategy")
    return stored


def record_preflight(session: Session, operator: str, recorded_at: datetime) -> PaperReleasePreflight:
    """Store FAIL. The stored blockers are recorded and no worker is started."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleasePreflight).where(PaperReleasePreflight.rule_version == PREFLIGHT_VERSION))
    if existing is not None:
        return existing
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    reaches = session.scalar(select(RuntimeUpgrade.id).where(RuntimeUpgrade.to_spec == 493))
    live = session.get(CollectionCheckpoint, "live_blocks")
    candles = session.get(CollectionCheckpoint, CANDLES)
    job = session.get(CollectionJob, JOB_ID)
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    if (
        len(gaps) != 1
        or reaches is not None
        or live is None
        or candles is None
        or live.last_block is None
        or candles.last_block is None
        or int(live.last_block) <= int(candles.last_block)
        or job is None
        or job.cursor is None
        or job.status != "paused"
        or not hashes
        or any(code_hash != "0" for code_hash in hashes)
    ):
        raise ConfigError("preflight")
    after_block, missing = gaps[0]
    lag = int(live.last_block) - int(candles.last_block)
    cursor = str(job.cursor)
    jobs_before = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    approval = record_approval(session, operator, recorded_at)
    decision = session.get(CertificationResult, approval.decision_id)
    if decision is None or decision.state != "FAIL" or "://" in decision.evidence:
        raise ConfigError("preflight")
    row = PaperReleasePreflight(
        rule_version=PREFLIGHT_VERSION,
        decision_id=decision.id,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        runtime_reaches_493=False,
        lag_blocks=lag,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        code_hash_status="unverifiable",
        worker_started=False,
        evidence=(
            f"gap of {missing} blocks after {after_block}; no row reaches spec 493; lag {lag}; "
            f"job {JOB_ID} stays paused at cursor {cursor}; code hash unverifiable; "
            f"{decision.evidence}; no worker was started"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("preflight")
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    jobs_after = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    if again is None or str(again.cursor) != cursor or again.status != "paused" or jobs_after != jobs_before:
        raise ConfigError("job")
    return row


def record_shadow(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseShadow:
    """Store not_opened. No account is opened and the active book is unchanged."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleaseShadow).where(PaperReleaseShadow.rule_version == SHADOW_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accounts != 0 or journal != 0:
        raise ConfigError("account")
    row = PaperReleaseShadow(
        rule_version=SHADOW_VERSION,
        state="not_opened",
        paper_accounts=0,
        journal_entries=0,
        paper_account_id=None,
        active_changed=False,
        virtual_capital_rao=None,
        evidence="paper accounts 0; journal entries 0; no account was opened; the active book is unchanged",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    journal_after = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accounts_after != 0 or journal_after != 0:
        raise ConfigError("account")
    return row


def record_canary(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseCanary:
    """Store refused. No canary approval is stored and no account is opened."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleaseCanary).where(PaperReleaseCanary.rule_version == CANARY_VERSION))
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0:
        raise ConfigError("account")
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("canary")
    row = PaperReleaseCanary(
        rule_version=CANARY_VERSION,
        state="refused",
        paper_accounts=0,
        canary_approved=False,
        activated=False,
        governance_present=False,
        virtual_capital_rao=None,
        exposure_rao=None,
        paper_account_id=None,
        evidence=(
            "no separate canary approval is stored; virtual capital empty; exposure empty; "
            "reactivate raises approval; no account was opened; a canary refusal is not an activation"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != before or any(status == "VALIDATED" for _, status in after) or accounts_after != 0:
        raise ConfigError("strategy")
    return row


def record_activation(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseActivation:
    """Store refused. The release, governance, and certification decision are rechecked."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(PaperReleaseActivation).where(PaperReleaseActivation.rule_version == ACTIVATION_VERSION)
    )
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0:
        raise ConfigError("account")
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("activation")
    release = record_release(session, operator, recorded_at)
    preflight = record_preflight(session, operator, recorded_at)
    decision = session.get(CertificationResult, preflight.decision_id)
    if (
        release.state != "REJECTED"
        or release.governance_present
        or preflight.state != "FAIL"
        or decision is None
        or decision.state != "FAIL"
        or "://" in decision.evidence
    ):
        raise ConfigError("activation")
    row = PaperReleaseActivation(
        rule_version=ACTIVATION_VERSION,
        decision_id=decision.id,
        state="refused",
        release_state="REJECTED",
        preflight_state="FAIL",
        governance_present=False,
        activated=False,
        paper_account_id=None,
        evidence=(
            "release REJECTED; btbs.governance_versions is absent; preflight FAIL; "
            f"{decision.evidence}; reactivate raises approval; no account was opened"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("activation")
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != before or any(status == "VALIDATED" for _, status in after) or accounts_after != 0 or release.state != "REJECTED":
        raise ConfigError("strategy")
    return row


def record_validation(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseValidation:
    """Store NOT_EVALUATED. No release is active and run 82 is not drift."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(PaperReleaseValidation).where(PaperReleaseValidation.rule_version == VALIDATION_VERSION)
    )
    if existing is not None:
        return existing
    active = int(
        session.scalar(
            select(func.count()).select_from(PaperReleaseActivation).where(PaperReleaseActivation.activated.is_(True))
        )
        or 0
    )
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    stored = session.get(BacktestRun, 82)
    if active != 0 or journal != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("validation")
    net = int(stored.net_pnl_rao)
    row = PaperReleaseValidation(
        rule_version=VALIDATION_VERSION,
        state="NOT_EVALUATED",
        active_releases=0,
        journal_entries=0,
        drift=None,
        copied_run_id=None,
        evidence="active releases 0; journal entries 0; drift empty; run 82 is not a drift result",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    if again is None or int(again.net_pnl_rao) != net:
        raise ConfigError("validation")
    return row


def record_suspension(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseSuspension:
    """Store not_transitioned. Nothing is active and no release is restored."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(PaperReleaseSuspension).where(PaperReleaseSuspension.rule_version == SUSPENSION_VERSION)
    )
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    active = int(
        session.scalar(
            select(func.count()).select_from(PaperReleaseActivation).where(PaperReleaseActivation.activated.is_(True))
        )
        or 0
    )
    approved = int(
        session.scalar(select(func.count()).select_from(PaperRelease).where(PaperRelease.state != "REJECTED")) or 0
    )
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if active != 0 or approved != 0 or accounts != 0:
        raise ConfigError("suspension")
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("suspension")
    row = PaperReleaseSuspension(
        rule_version=SUSPENSION_VERSION,
        state="not_transitioned",
        active_releases=0,
        approved_releases=0,
        restored=False,
        restored_release_id=None,
        governance_present=False,
        evidence=(
            "active releases 0; approved releases 0; btbs.governance_versions is absent; "
            "reactivate raises approval; no release was restored"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != before or any(status == "VALIDATED" for _, status in after) or accounts_after != 0:
        raise ConfigError("strategy")
    return row


def record_lifecycle(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseLifecycle:
    """Store REJECTED. The other release states are not written and job 109 stays paused."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleaseLifecycle).where(PaperReleaseLifecycle.rule_version == LIFECYCLE_VERSION))
    if existing is not None:
        return existing
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("job")
    cursor = str(job.cursor)
    jobs_before = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    release = record_release(session, operator, recorded_at)
    if release.state != "REJECTED":
        raise ConfigError("lifecycle")
    row = PaperReleaseLifecycle(
        rule_version=LIFECYCLE_VERSION,
        state="REJECTED",
        other_states_written=False,
        unwritten=UNWRITTEN,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=(
            f"state REJECTED; unwritten {UNWRITTEN}; "
            f"job {JOB_ID} stays paused at cursor {cursor}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    jobs_after = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    others = int(session.scalar(select(func.count()).select_from(PaperRelease).where(PaperRelease.state != "REJECTED")) or 0)
    if again is None or str(again.cursor) != cursor or again.status != "paused" or jobs_after != jobs_before or others != 0:
        raise ConfigError("job")
    return row


def record_reliability(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseReliability:
    """Store NOT_EVALUATED. Job 109 is read and left paused. No fault is injected."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(PaperReleaseReliability).where(PaperReleaseReliability.rule_version == RELIABILITY_VERSION)
    )
    if existing is not None:
        return existing
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("job")
    cursor = str(job.cursor)
    error = job.last_error or ""
    checkpoints = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    cited = "historical_references" if "historical_references" in error else "stored error has no historical_references marker"
    row = PaperReleaseReliability(
        rule_version=RELIABILITY_VERSION,
        state="NOT_EVALUATED",
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        checkpoint_rows=checkpoints,
        recovery_time="NOT_EVALUATED",
        fault_injected=False,
        worker_stopped=False,
        evidence=(
            f"archive job {JOB_ID} cursor {cursor} status paused; {cited}; "
            f"checkpoints {checkpoints}; recovery time NOT_EVALUATED; "
            "no worker was stopped; no checkpoint was deleted; no fault was injected"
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
    if str(job.cursor) != cursor or job.status != "paused" or (job.last_error or "") != error:
        raise ConfigError("job")
    after = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    if after != checkpoints:
        raise ConfigError("checkpoint")
    return row


def _certified(session: Session, code: str) -> CertificationResult | None:
    requirement = session.scalar(select(CertificationRequirement).where(CertificationRequirement.code == code))
    if requirement is None:
        return None
    return session.scalar(
        select(CertificationResult)
        .where(
            CertificationResult.requirement_id == requirement.id,
            CertificationResult.rule_version != "m16-cert-v1",
        )
        .order_by(CertificationResult.id.desc())
    )


def record_security(session: Session, operator: str, recorded_at: datetime) -> PaperReleaseSecurity:
    """Store FAIL. The signing scan is read and the Mission 16 decision stays FAIL."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperReleaseSecurity).where(PaperReleaseSecurity.rule_version == SECURITY_VERSION))
    if existing is not None:
        return existing
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0:
        raise ConfigError("account")
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    if signing_offenders():
        raise ConfigError("security")
    approval = record_approval(session, operator, recorded_at)
    decision = session.get(CertificationResult, approval.decision_id)
    isolation = _certified(session, "signing_isolation")
    governance = _certified(session, "governance_gate")
    if (
        decision is None
        or decision.state != "FAIL"
        or decision.execution_enabled
        or "://" in decision.evidence
        or isolation is None
        or isolation.state != "PASS"
        or governance is None
        or governance.state != "FAIL"
    ):
        raise ConfigError("security")
    row = PaperReleaseSecurity(
        rule_version=SECURITY_VERSION,
        decision_id=decision.id,
        state="FAIL",
        isolation_clear=True,
        governance_present=False,
        decision_state="FAIL",
        evidence=(
            "signing scan clear; governance_gate FAIL; "
            f"{decision.evidence}; btbs.governance_versions is absent; "
            "paper approval does not authorize live trading"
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
    accounts_after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    still_absent = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is None
    if after != before or any(status == "VALIDATED" for _, status in after) or accounts_after != 0 or not still_absent:
        raise ConfigError("strategy")
    return row


def _fingerprint() -> str:
    payload = {
        "campaign_rows": 0,
        "code_hash_status": "unverifiable",
        "exposure_rao": None,
        "governance": "absent",
        "packaged": False,
        "rule_version": RULE_VERSION,
        "state": "REJECTED",
        "virtual_capital_rao": None,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
