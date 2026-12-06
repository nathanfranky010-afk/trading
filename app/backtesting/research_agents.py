"""Record one agent-contract reading. No tool is granted."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.lifecycle import reactivate
from app.backtesting.paper_release import record_approval, record_release
from app.backtesting.research_orchestration import TEMPLATES
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob, SubnetCorrelation
from app.database.models.btrs import RiskDecision
from app.database.models.btbs import (
    AgentContract,
    AgentCoordinator,
    AgentAdversarial,
    AgentAggregation,
    AgentDecision,
    AgentPermission,
    AgentProvenance,
    AgentReliability,
    AgentReproduction,
    AgentRiskReview,
    AgentResearch,
    AgentValidation,
    BacktestRun,
    CertificationResult,
    ResearchCampaign,
    PromotionRequest,
    ResearchDataset,
    ResearchHypothesis,
    ResearchWorkflow,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btss import Strategy, StrategyVersion

CONTRACT_VERSION = "m24-contract-v1"
COORDINATOR_VERSION = "m24-coordinator-v1"
PROVENANCE_VERSION = "m24-provenance-v1"
RESEARCH_VERSION = "m24-research-v1"
VALIDATION_VERSION = "m24-validation-v1"
ADVERSARIAL_VERSION = "m24-adversarial-v1"
RISK_VERSION = "m24-risk-v1"
AGGREGATION_VERSION = "m24-aggregation-v1"
DECISION_VERSION = "m24-decision-v1"
PERMISSION_VERSION = "m24-permission-v1"
REPRODUCTION_VERSION = "m24-reproduction-v1"
RELIABILITY_VERSION = "m24-reliability-v1"
ROLES = "coordinator,provenance,research,validation,adversarial,portfolio,risk,aggregation,decision"
JOB_ID = 109


def record_contract(session: Session, operator: str, recorded_at: datetime) -> AgentContract:
    """Store uncontracted. The nine roles abstain and no tool is granted."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentContract).where(AgentContract.rule_version == CONTRACT_VERSION))
    if existing is not None:
        return existing
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0 or any(status == "VALIDATED" for _, status in before):
        raise ConfigError("contract")
    row = AgentContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        roles=ROLES,
        role_count=9,
        abstained=True,
        authority=None,
        tools_granted=False,
        evidence=f"roles {ROLES} abstain; authority empty; no tool was granted",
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


def record_coordinator(session: Session, operator: str, recorded_at: datetime) -> AgentCoordinator:
    """Store not_scheduled. Job 109 stays paused and no privilege is escalated."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentCoordinator).where(AgentCoordinator.rule_version == COORDINATOR_VERSION))
    if existing is not None:
        return existing
    contract = record_contract(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    if contract.state != "uncontracted" or job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("coordinator")
    cursor = str(job.cursor)
    jobs_before = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    workflows = int(session.scalar(select(func.count()).select_from(ResearchWorkflow)) or 0)
    if workflows != 0:
        raise ConfigError("coordinator")
    row = AgentCoordinator(
        rule_version=COORDINATOR_VERSION,
        state="not_scheduled",
        tasks=0,
        graph_edges=0,
        scheduled_jobs=0,
        privilege_escalated=False,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=(
            f"tasks 0; dependency edges 0; scheduled jobs 0; "
            f"job {JOB_ID} stays paused at cursor {cursor}; no privilege was escalated"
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
    if again is None or str(again.cursor) != cursor or again.status != "paused" or jobs_after != jobs_before:
        raise ConfigError("job")
    return row


def record_provenance(session: Session, operator: str, recorded_at: datetime) -> AgentProvenance:
    """Store unverified. The measured gap is the reason, and no observation is fabricated."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentProvenance).where(AgentProvenance.rule_version == PROVENANCE_VERSION))
    if existing is not None:
        return existing
    coordinator = record_coordinator(session, operator, recorded_at)
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    unsupported = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0
    )
    entries = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if coordinator.state != "not_scheduled" or len(gaps) != 1 or unsupported != 0 or entries != 0:
        raise ConfigError("provenance")
    after_block, missing = gaps[0]
    row = AgentProvenance(
        rule_version=PROVENANCE_VERSION,
        state="unverified",
        gap_after_block=after_block,
        gap_blocks=missing,
        spec_494_blocks=0,
        observations=0,
        fabricated=False,
        event_time=None,
        observation_time=None,
        availability_time=None,
        evidence=(
            f"gap of {missing} blocks after {after_block}; no stored spec 494 block; "
            "event, observation, and availability times empty; no observation was fabricated"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_research(session: Session, operator: str, recorded_at: datetime) -> AgentResearch:
    """Store not_authorized. The templates stay unbound and no campaign is authorized."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentResearch).where(AgentResearch.rule_version == RESEARCH_VERSION))
    if existing is not None:
        return existing
    provenance = record_provenance(session, operator, recorded_at)
    campaigns = int(session.scalar(select(func.count()).select_from(ResearchCampaign)) or 0)
    hypotheses = int(session.scalar(select(func.count()).select_from(ResearchHypothesis)) or 0)
    if provenance.state != "unverified" or campaigns != 0 or hypotheses != 0 or TEMPLATES.count(",") != 3:
        raise ConfigError("research")
    row = AgentResearch(
        rule_version=RESEARCH_VERSION,
        state="not_authorized",
        templates=TEMPLATES,
        campaigns=0,
        bound_hypotheses=0,
        authorized=False,
        evidence=(
            f"campaigns 0; templates {TEMPLATES} unbound; "
            "the research agent does not authorize its own campaign"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_validation(session: Session, operator: str, recorded_at: datetime) -> AgentValidation:
    """Store NOT_EVALUATED. The holdout stays unsearched and run 82 is not copied."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentValidation).where(AgentValidation.rule_version == VALIDATION_VERSION))
    if existing is not None:
        return existing
    research = record_research(session, operator, recorded_at)
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    stored = session.get(BacktestRun, 82)
    if research.state != "not_authorized" or accepted != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("validation")
    net = int(stored.net_pnl_rao)
    row = AgentValidation(
        rule_version=VALIDATION_VERSION,
        state="NOT_EVALUATED",
        holdout_searched=False,
        cross_subnet=False,
        significance=None,
        copied_run_id=None,
        copied_conclusion=False,
        accepted_datasets=0,
        evidence=(
            "holdout not searched; cross_subnet false; significance empty; "
            "the research-agent conclusion was not copied; run 82 was not copied"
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
        raise ConfigError("validation")
    return row


def record_adversarial(session: Session, operator: str, recorded_at: datetime) -> AgentAdversarial:
    """Store abstained. The gap, the empty paper outcome, and the rejected release stay."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentAdversarial).where(AgentAdversarial.rule_version == ADVERSARIAL_VERSION))
    if existing is not None:
        return existing
    validation = record_validation(session, operator, recorded_at)
    provenance = session.scalar(select(AgentProvenance).where(AgentProvenance.rule_version == PROVENANCE_VERSION))
    release = record_release(session, operator, recorded_at)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    entries = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if (
        validation.state != "NOT_EVALUATED"
        or provenance is None
        or release.state != "REJECTED"
        or accounts != 0
        or entries != 0
    ):
        raise ConfigError("adversarial")
    row = AgentAdversarial(
        rule_version=ADVERSARIAL_VERSION,
        release_id=release.id,
        state="abstained",
        gap_after_block=provenance.gap_after_block,
        gap_blocks=provenance.gap_blocks,
        paper_accounts=0,
        paper_entries=0,
        release_state="REJECTED",
        findings_removed=0,
        evidence=(
            f"gap of {provenance.gap_blocks} blocks after {provenance.gap_after_block}; "
            "paper outcome absent; release REJECTED; no finding was deleted"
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


def record_risk(session: Session, operator: str, recorded_at: datetime) -> AgentRiskReview:
    """Store NOT_EVALUATED. No APPROVE decision is written."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentRiskReview).where(AgentRiskReview.rule_version == RISK_VERSION))
    if existing is not None:
        return existing
    adversarial = record_adversarial(session, operator, recorded_at)
    correlations = int(session.scalar(select(func.count()).select_from(SubnetCorrelation)) or 0)
    decisions = int(session.scalar(select(func.count()).select_from(RiskDecision)) or 0)
    approvals = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    if adversarial.state != "abstained" or correlations != 0 or decisions != 0 or approvals != 0:
        raise ConfigError("risk")
    row = AgentRiskReview(
        rule_version=RISK_VERSION,
        state="NOT_EVALUATED",
        correlation_rows=0,
        virtual_capital_rao=None,
        risk_decisions=0,
        approving_decisions=0,
        wrote_approve=False,
        evidence="correlation rows 0; virtual capital empty; BTRS decisions 0; no APPROVE decision was written",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(session.scalar(select(func.count()).select_from(RiskDecision)) or 0)
    if after != 0:
        raise ConfigError("risk")
    return row


def record_aggregation(session: Session, operator: str, recorded_at: datetime) -> AgentAggregation:
    """Store unresolved. Missing evidence stays listed and confidence stays empty."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentAggregation).where(AgentAggregation.rule_version == AGGREGATION_VERSION))
    if existing is not None:
        return existing
    review = record_risk(session, operator, recorded_at)
    approval = record_approval(session, operator, recorded_at)
    decision = session.get(CertificationResult, approval.decision_id)
    provenance = session.scalar(select(AgentProvenance).where(AgentProvenance.rule_version == PROVENANCE_VERSION))
    release = record_release(session, operator, recorded_at)
    if (
        review.state != "NOT_EVALUATED"
        or approval.state != "refused"
        or decision is None
        or decision.state != "FAIL"
        or provenance is None
        or release.state != "REJECTED"
        or "://" in decision.evidence
    ):
        raise ConfigError("aggregation")
    row = AgentAggregation(
        rule_version=AGGREGATION_VERSION,
        decision_id=decision.id,
        state="unresolved",
        gap_after_block=provenance.gap_after_block,
        gap_blocks=provenance.gap_blocks,
        confidence=None,
        agreement_is_proof=False,
        decision_state="FAIL",
        release_state="REJECTED",
        evidence=(
            f"gap of {provenance.gap_blocks} blocks after {provenance.gap_after_block}; "
            "paper outcome absent; release REJECTED; certification FAIL; "
            "confidence empty; agreement is not proof"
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


def record_decision(session: Session, operator: str, recorded_at: datetime) -> AgentDecision:
    """Store not_authorized. A recommendation grants no release, promotion, or account."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentDecision).where(AgentDecision.rule_version == DECISION_VERSION))
    if existing is not None:
        return existing
    aggregation = record_aggregation(session, operator, recorded_at)
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    promotions = int(session.scalar(select(func.count()).select_from(PromotionRequest)) or 0)
    if aggregation.state != "unresolved" or not refused or accounts != 0 or promotions != 0:
        raise ConfigError("decision")
    row = AgentDecision(
        rule_version=DECISION_VERSION,
        state="not_authorized",
        recommendation_is_authorization=False,
        release_granted=False,
        promotion_granted=False,
        account_opened=False,
        evidence=(
            "a recommendation is not an authorization; reactivate raises approval; "
            "no release, promotion, or account was granted"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0) != 0:
        raise ConfigError("account")
    return row


def record_permission(session: Session, operator: str, recorded_at: datetime) -> AgentPermission:
    """Store refused. The default is read-only and every limit stays empty."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentPermission).where(AgentPermission.rule_version == PERMISSION_VERSION))
    if existing is not None:
        return existing
    decision = record_decision(session, operator, recorded_at)
    contract = session.scalar(select(AgentContract).where(AgentContract.rule_version == CONTRACT_VERSION))
    if decision.state != "not_authorized" or contract is None or contract.tools_granted:
        raise ConfigError("permission")
    row = AgentPermission(
        rule_version=PERMISSION_VERSION,
        state="refused",
        read_only=True,
        tools_granted=False,
        budget_limit=None,
        timeout_seconds=None,
        memory_quota=None,
        evidence="read-only default; no tool was granted; budget, timeout, and memory quota stay empty",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_reproduction(session: Session, operator: str, recorded_at: datetime) -> AgentReproduction:
    """Store NOT_EVALUATED. Code hashes of 0 leave the agent version unverifiable."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentReproduction).where(AgentReproduction.rule_version == REPRODUCTION_VERSION))
    if existing is not None:
        return existing
    permission = record_permission(session, operator, recorded_at)
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    if permission.state != "refused" or not hashes or any(code_hash != "0" for code_hash in hashes):
        raise ConfigError("reproduction")
    row = AgentReproduction(
        rule_version=REPRODUCTION_VERSION,
        state="NOT_EVALUATED",
        code_hash_status="unverifiable",
        version_rows=len(hashes),
        seed=None,
        evidence=f"version rows {len(hashes)}; code hashes are 0; agent version unverifiable; seeds empty",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    if again != hashes:
        raise ConfigError("reproduction")
    return row


def record_reliability(session: Session, operator: str, recorded_at: datetime) -> AgentReliability:
    """Store NOT_EVALUATED. Job 109 is read and left paused. No fault is injected."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(AgentReliability).where(AgentReliability.rule_version == RELIABILITY_VERSION))
    if existing is not None:
        return existing
    reproduction = record_reproduction(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    if reproduction.state != "NOT_EVALUATED" or job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("reliability")
    cursor = str(job.cursor)
    error = job.last_error or ""
    checkpoints = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    cited = "historical_references" if "historical_references" in error else "stored error has no historical_references marker"
    row = AgentReliability(
        rule_version=RELIABILITY_VERSION,
        state="NOT_EVALUATED",
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        checkpoint_rows=checkpoints,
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
