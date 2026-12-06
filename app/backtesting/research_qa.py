"""Record quality-assurance readings. No quality score is stored."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.backtesting.lifecycle import reactivate
from app.backtesting.paper_release import record_approval, record_release
from app.backtesting.research_agents import ROLES, record_decision
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob
from app.database.models.auth import User
from app.database.models.btbs import (
    BacktestRun,
    QaBenchmark,
    QaContract,
    QaEvidence,
    QaIndependence,
    CertificationResult,
    QaDrift,
    QaGovernance,
    QaIncident,
    QaLifecycle,
    QaPackage,
    QaReliability,
    QaSecurity,
    QaStatistics,
    ResearchDataset,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btss import Strategy, StrategyVersion

CONTRACT_VERSION = "m25-contract-v1"
BENCHMARK_VERSION = "m25-benchmark-v1"
EVIDENCE_VERSION = "m25-evidence-v1"
STATISTICS_VERSION = "m25-statistics-v1"
INDEPENDENCE_VERSION = "m25-independence-v1"
RELIABILITY_VERSION = "m25-reliability-v1"
SECURITY_VERSION = "m25-security-v1"
DRIFT_VERSION = "m25-drift-v1"
PACKAGE_VERSION = "m25-package-v1"
LIFECYCLE_VERSION = "m25-lifecycle-v1"
INCIDENT_VERSION = "m25-incident-v1"
GOVERNANCE_VERSION = "m25-governance-v1"
UNWRITTEN = "DRAFT,EVALUATING,ELIGIBLE_FOR_REVIEW,CERTIFIED,RESTRICTED,SUSPENDED,EXPIRED,REVOKED"
JOB_ID = 109
OBLIGATIONS = "evidence,statistics,reproducibility,reliability,independence,security"


def record_contract(session: Session, operator: str, recorded_at: datetime) -> QaContract:
    """Store uncontracted. The nine roles abstain and no quality score is stored."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaContract).where(QaContract.rule_version == CONTRACT_VERSION))
    if existing is not None:
        return existing
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0 or any(status == "VALIDATED" for _, status in before) or ROLES.count(",") != 8:
        raise ConfigError("contract")
    row = QaContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        roles=ROLES,
        role_count=9,
        abstained=True,
        obligations=OBLIGATIONS,
        obligations_met=False,
        eligible=False,
        budget_limit=None,
        timeout_seconds=None,
        memory_quota=None,
        quality_score=None,
        evidence=(
            f"roles {ROLES} abstain; obligations {OBLIGATIONS} unmet; "
            "eligibility false; budget, timeout, and memory quota empty; no quality score is stored"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    if after != before or int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0) != 0:
        raise ConfigError("contract")
    return row


def record_benchmark(session: Session, operator: str, recorded_at: datetime) -> QaBenchmark:
    """Store NOT_EVALUATED. Known-valid cases are 0 and the gap is the known-invalid case."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaBenchmark).where(QaBenchmark.rule_version == BENCHMARK_VERSION))
    if existing is not None:
        return existing
    contract = record_contract(session, operator, recorded_at)
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    unsupported = int(session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0)
    if contract.state != "uncontracted" or len(gaps) != 1 or unsupported != 0:
        raise ConfigError("benchmark")
    after_block, missing = gaps[0]
    row = QaBenchmark(
        rule_version=BENCHMARK_VERSION,
        state="NOT_EVALUATED",
        known_valid=0,
        gap_after_block=after_block,
        gap_blocks=missing,
        spec_494_blocks=0,
        fabricated=False,
        tuned=False,
        coverage=None,
        evidence=(
            f"known-valid cases 0; known-invalid case is the gap of {missing} blocks after {after_block}; "
            "no fixture block was fabricated; the suite was not used to tune an agent; coverage empty"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_evidence(session: Session, operator: str, recorded_at: datetime) -> QaEvidence:
    """Store unverified. The absent paper outcome stays empty."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaEvidence).where(QaEvidence.rule_version == EVIDENCE_VERSION))
    if existing is not None:
        return existing
    benchmark = record_benchmark(session, operator, recorded_at)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    entries = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if benchmark.state != "NOT_EVALUATED" or benchmark.spec_494_blocks != 0 or accounts != 0 or entries != 0:
        raise ConfigError("evidence")
    row = QaEvidence(
        rule_version=EVIDENCE_VERSION,
        state="unverified",
        gap_after_block=benchmark.gap_after_block,
        gap_blocks=benchmark.gap_blocks,
        spec_494_blocks=0,
        observations=0,
        paper_accounts=0,
        paper_entries=0,
        fabricated=False,
        claim_supported=False,
        outcome_rao=None,
        evidence=(
            f"gap of {benchmark.gap_blocks} blocks after {benchmark.gap_after_block}; "
            "paper outcome absent; no stored spec 494 block; no observation was fabricated"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_statistics(session: Session, operator: str, recorded_at: datetime) -> QaStatistics:
    """Store NOT_EVALUATED. The holdout stays unsearched and run 82 is not copied."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaStatistics).where(QaStatistics.rule_version == STATISTICS_VERSION))
    if existing is not None:
        return existing
    evidence = record_evidence(session, operator, recorded_at)
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    stored = session.get(BacktestRun, 82)
    if evidence.state != "unverified" or accepted != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("statistics")
    net = int(stored.net_pnl_rao)
    row = QaStatistics(
        rule_version=STATISTICS_VERSION,
        state="NOT_EVALUATED",
        holdout_searched=False,
        cross_subnet=False,
        significance=None,
        calibration=None,
        sample_adequacy=None,
        agreement_is_result=False,
        copied_run_id=None,
        accepted_datasets=0,
        evidence=(
            "holdout not searched; cross_subnet false; significance empty; calibration empty; "
            "sample adequacy empty; agreement is not a statistical result; run 82 was not copied"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    if again is None or int(again.net_pnl_rao) != net or row.copied_run_id is not None:
        raise ConfigError("statistics")
    return row


def record_independence(session: Session, operator: str, recorded_at: datetime) -> QaIndependence:
    """Store unresolved. Shared inputs and one admin are not independent review."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaIndependence).where(QaIndependence.rule_version == INDEPENDENCE_VERSION))
    if existing is not None:
        return existing
    statistics = record_statistics(session, operator, recorded_at)
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    reviewers = int(session.scalar(select(func.count()).select_from(User).where(User.role == "reviewer")) or 0)
    if statistics.state != "NOT_EVALUATED" or not hashes or any(code_hash != "0" for code_hash in hashes) or reviewers != 0:
        raise ConfigError("independence")
    row = QaIndependence(
        rule_version=INDEPENDENCE_VERSION,
        state="unresolved",
        shared_inputs=True,
        separate_methods=False,
        independent_reviewers=0,
        agreement_is_proof=False,
        code_hash_status="unverifiable",
        version_rows=len(hashes),
        evidence=(
            f"version rows {len(hashes)}; code hashes are 0; shared warehouse; separate methods absent; "
            "independent reviewers 0; agreement is not proof"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_reliability(session: Session, operator: str, recorded_at: datetime) -> QaReliability:
    """Store NOT_EVALUATED. Job 109 is read and left paused. No fault is injected."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaReliability).where(QaReliability.rule_version == RELIABILITY_VERSION))
    if existing is not None:
        return existing
    independence = record_independence(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    if independence.state != "unresolved" or job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("reliability")
    cursor = str(job.cursor)
    error = job.last_error or ""
    checkpoints = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    cited = "historical_references" if "historical_references" in error else "stored error has no historical_references marker"
    row = QaReliability(
        rule_version=RELIABILITY_VERSION,
        state="NOT_EVALUATED",
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        checkpoint_rows=checkpoints,
        fault_injected=False,
        worker_stopped=False,
        recovery_time="NOT_EVALUATED",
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


def record_security(session: Session, operator: str, recorded_at: datetime) -> QaSecurity:
    """Store refused. A clear signing scan does not grant a tool."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaSecurity).where(QaSecurity.rule_version == SECURITY_VERSION))
    if existing is not None:
        return existing
    reliability = record_reliability(session, operator, recorded_at)
    offenders = signing_offenders()
    if reliability.state != "NOT_EVALUATED" or offenders:
        raise ConfigError("security")
    row = QaSecurity(
        rule_version=SECURITY_VERSION,
        state="refused",
        tools_granted=False,
        injection_overrides=False,
        isolation_clear=True,
        evidence="signing scan clear; no tool was granted; untrusted text does not change authorization",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("evidence")
    session.add(row)
    session.flush()
    return row


def record_drift(session: Session, operator: str, recorded_at: datetime) -> QaDrift:
    """Store NOT_EVALUATED. The stored gap is not converted into a drift statistic."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaDrift).where(QaDrift.rule_version == DRIFT_VERSION))
    if existing is not None:
        return existing
    security = record_security(session, operator, recorded_at)
    benchmark = session.scalar(select(QaBenchmark).where(QaBenchmark.rule_version == BENCHMARK_VERSION))
    if security.state != "refused" or benchmark is None:
        raise ConfigError("drift")
    row = QaDrift(
        rule_version=DRIFT_VERSION,
        state="NOT_EVALUATED",
        gap_after_block=benchmark.gap_after_block,
        gap_blocks=benchmark.gap_blocks,
        threshold=None,
        uncertainty=None,
        drift_statistic=None,
        gap_is_drift=False,
        evidence=(
            f"gap of {benchmark.gap_blocks} blocks after {benchmark.gap_after_block} is not a drift statistic; "
            "threshold empty; uncertainty empty"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _fingerprint() -> str:
    payload = {
        "certified": False,
        "eligible": False,
        "obligations": OBLIGATIONS,
        "obligations_met": False,
        "rule_version": PACKAGE_VERSION,
        "state": "ineligible",
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def record_package(session: Session, operator: str, recorded_at: datetime) -> QaPackage:
    """Store ineligible. The fingerprint identifies the refusal, not a certification."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaPackage).where(QaPackage.rule_version == PACKAGE_VERSION))
    if existing is not None:
        return existing
    drift = record_drift(session, operator, recorded_at)
    if drift.state != "NOT_EVALUATED":
        raise ConfigError("package")
    fingerprint = _fingerprint()
    row = QaPackage(
        rule_version=PACKAGE_VERSION,
        state="ineligible",
        eligible=False,
        certified=False,
        fingerprint=fingerprint,
        evidence=f"obligations unmet; eligible false; fingerprint {fingerprint}; this package is not certified",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_lifecycle(session: Session, operator: str, recorded_at: datetime) -> QaLifecycle:
    """Store REJECTED. CERTIFIED stays unwritten and no approval is inherited."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaLifecycle).where(QaLifecycle.rule_version == LIFECYCLE_VERSION))
    if existing is not None:
        return existing
    package = record_package(session, operator, recorded_at)
    if package.state != "ineligible" or package.certified:
        raise ConfigError("lifecycle")
    row = QaLifecycle(
        rule_version=LIFECYCLE_VERSION,
        state="REJECTED",
        unwritten=UNWRITTEN,
        certified=False,
        self_certified=False,
        inherited=False,
        human_approval=False,
        evidence=f"states {UNWRITTEN} unwritten; self-certification false; inherited approval false; human approval false",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_incident(session: Session, operator: str, recorded_at: datetime) -> QaIncident:
    """Store preserved. The gap and the failed certification stay, and nothing is restored."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaIncident).where(QaIncident.rule_version == INCIDENT_VERSION))
    if existing is not None:
        return existing
    lifecycle = record_lifecycle(session, operator, recorded_at)
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    approval = record_approval(session, operator, recorded_at)
    decision = session.get(CertificationResult, approval.decision_id)
    benchmark = session.scalar(select(QaBenchmark).where(QaBenchmark.rule_version == BENCHMARK_VERSION))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if (
        lifecycle.state != "REJECTED"
        or not refused
        or approval.state != "refused"
        or decision is None
        or decision.state != "FAIL"
        or benchmark is None
        or accounts != 0
        or "://" in decision.evidence
    ):
        raise ConfigError("incident")
    row = QaIncident(
        rule_version=INCIDENT_VERSION,
        decision_id=decision.id,
        state="preserved",
        restored=False,
        decision_state="FAIL",
        gap_after_block=benchmark.gap_after_block,
        gap_blocks=benchmark.gap_blocks,
        paper_accounts=0,
        evidence=(
            f"gap of {benchmark.gap_blocks} blocks after {benchmark.gap_after_block}; "
            "certification FAIL; reactivate raises approval; no certification was restored"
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
    if int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0) != 0:
        raise ConfigError("account")
    return row


def record_governance(session: Session, operator: str, recorded_at: datetime) -> QaGovernance:
    """Store FAIL. Certification does not authorize live trading."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(QaGovernance).where(QaGovernance.rule_version == GOVERNANCE_VERSION))
    if existing is not None:
        return existing
    agent = record_decision(session, operator, recorded_at)
    incident = record_incident(session, operator, recorded_at)
    release = record_release(session, operator, recorded_at)
    decision = session.get(CertificationResult, incident.decision_id)
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if (
        incident.state != "preserved"
        or agent.state != "not_authorized"
        or release.state != "REJECTED"
        or decision is None
        or decision.state != "FAIL"
        or present
        or "://" in decision.evidence
    ):
        raise ConfigError("governance")
    row = QaGovernance(
        rule_version=GOVERNANCE_VERSION,
        decision_id=decision.id,
        state="FAIL",
        decision_state="FAIL",
        release_state="REJECTED",
        agent_state="not_authorized",
        authorizes_live=False,
        governance_present=False,
        evidence=(
            "certification FAIL; release REJECTED; agent decision not_authorized; "
            "btbs.governance_versions is absent; certification does not authorize live trading"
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
    return row
