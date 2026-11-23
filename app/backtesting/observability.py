"""Record observability readings. A missing measurement stays unknown."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES
from app.backtesting.certification import signing_offenders
from app.backtesting.lifecycle import reactivate
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob
from app.database.models.btbs import (
    AgentContract,
    CertificationResult,
    ResearchCampaign,
    TelemetryAnomaly,
    TelemetryCause,
    TelemetryChain,
    TelemetryImpact,
    TelemetryRecovery,
    TelemetryResilience,
    TelemetrySecurity,
    TelemetrySlo,
    TelemetryContract,
    TelemetryPaper,
    TelemetryResearch,
    TelemetryTrace,
)
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE, LAG_ALERT_BLOCKS
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount, PaperFill
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy

TELEMETRY_VERSION = "m26-telemetry-v1"
TRACE_VERSION = "m26-trace-v1"
CHAIN_VERSION = "m26-chain-v1"
RESEARCH_VERSION = "m26-research-v1"
PAPER_VERSION = "m26-paper-v1"
ANOMALY_VERSION = "m26-anomaly-v1"
CAUSE_VERSION = "m26-cause-v1"
IMPACT_VERSION = "m26-impact-v1"
RECOVERY_VERSION = "m26-recovery-v1"
SLO_VERSION = "m26-slo-v1"
SECURITY_VERSION = "m26-security-v1"
RESILIENCE_VERSION = "m26-resilience-v1"
JOB_ID = 109


def record_telemetry(session: Session, operator: str, recorded_at: datetime) -> TelemetryContract:
    """Store unknown. No correlation ID, timestamp, or resource limit is invented."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryContract).where(TelemetryContract.rule_version == TELEMETRY_VERSION))
    if existing is not None:
        return existing
    before = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0 or any(status == "VALIDATED" for _, status in before):
        raise ConfigError("telemetry")
    row = TelemetryContract(
        rule_version=TELEMETRY_VERSION,
        state="unknown",
        correlation_ids=0,
        traces=0,
        spans=0,
        event_time=None,
        observation_time=None,
        availability_time=None,
        retention_seconds=None,
        resource_limit=None,
        evidence=(
            "correlation ids 0; traces 0; spans 0; event, observation, and availability times empty; "
            "retention and resource limit empty"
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
        raise ConfigError("telemetry")
    return row


def record_trace(session: Session, operator: str, recorded_at: datetime) -> TelemetryTrace:
    """Store unverified. Parent and child links stay empty."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryTrace).where(TelemetryTrace.rule_version == TRACE_VERSION))
    if existing is not None:
        return existing
    telemetry = record_telemetry(session, operator, recorded_at)
    if telemetry.state != "unknown":
        raise ConfigError("trace")
    row = TelemetryTrace(
        rule_version=TRACE_VERSION,
        state="unverified",
        parent_links=0,
        child_links=0,
        fabricated=False,
        evidence="parent links 0; child links 0; no missing link was fabricated",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_chain(session: Session, operator: str, recorded_at: datetime) -> TelemetryChain:
    """Store FAIL. The measured gap and the analytics lag stay above the existing alert."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryChain).where(TelemetryChain.rule_version == CHAIN_VERSION))
    if existing is not None:
        return existing
    trace = record_trace(session, operator, recorded_at)
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    unsupported = int(session.scalar(select(func.count()).select_from(Block).where(Block.spec_version == 494)) or 0)
    live = session.get(CollectionCheckpoint, "live_blocks")
    candles = session.get(CollectionCheckpoint, CANDLES)
    job = session.get(CollectionJob, JOB_ID)
    if (
        trace.state != "unverified"
        or len(gaps) != 1
        or unsupported != 0
        or live is None
        or live.last_block is None
        or candles is None
        or candles.last_block is None
        or job is None
        or job.cursor is None
        or job.status != "paused"
        or LAG_ALERT_BLOCKS != 10
    ):
        raise ConfigError("chain")
    lag = int(live.last_block) - int(candles.last_block)
    if lag <= LAG_ALERT_BLOCKS:
        raise ConfigError("chain")
    after_block, missing = gaps[0]
    cursor = str(job.cursor)
    row = TelemetryChain(
        rule_version=CHAIN_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        lag_blocks=lag,
        lag_alert_blocks=LAG_ALERT_BLOCKS,
        spec_494_blocks=0,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=(
            f"gap of {missing} blocks after {after_block}; analytics lag {lag} blocks; "
            f"lag alert {LAG_ALERT_BLOCKS}; no stored spec 494 block; "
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
    if again is None or str(again.cursor) != cursor or again.status != "paused":
        raise ConfigError("job")
    return row


def record_research(session: Session, operator: str, recorded_at: datetime) -> TelemetryResearch:
    """Store NOT_EVALUATED. Empty research tables stay unknown."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryResearch).where(TelemetryResearch.rule_version == RESEARCH_VERSION))
    if existing is not None:
        return existing
    chain = record_chain(session, operator, recorded_at)
    campaigns = int(session.scalar(select(func.count()).select_from(ResearchCampaign)) or 0)
    agents = int(session.scalar(select(func.count()).select_from(AgentContract)) or 0)
    certifications = int(session.scalar(select(func.count()).select_from(CertificationResult)) or 0)
    if chain.state != "FAIL" or campaigns != 0 or agents != 0 or certifications != 0:
        raise ConfigError("research")
    row = TelemetryResearch(
        rule_version=RESEARCH_VERSION,
        state="NOT_EVALUATED",
        campaigns=0,
        agent_rows=0,
        certification_rows=0,
        conclusion_changed=False,
        evidence="campaigns 0; agent rows 0; certification rows 0; no scientific conclusion was changed",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_paper(session: Session, operator: str, recorded_at: datetime) -> TelemetryPaper:
    """Store NOT_EVALUATED. An empty ledger is not execution quality."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryPaper).where(TelemetryPaper.rule_version == PAPER_VERSION))
    if existing is not None:
        return existing
    research = record_research(session, operator, recorded_at)
    decisions = int(session.scalar(select(func.count()).select_from(RiskDecision)) or 0)
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    fills = int(session.scalar(select(func.count()).select_from(PaperFill)) or 0)
    orders = int(session.scalar(select(func.count()).select_from(ExecutionOrder)) or 0)
    if research.state != "NOT_EVALUATED" or decisions != 0 or accounts != 0 or fills != 0 or orders != 0:
        raise ConfigError("paper")
    row = TelemetryPaper(
        rule_version=PAPER_VERSION,
        state="NOT_EVALUATED",
        risk_decisions=0,
        paper_accounts=0,
        paper_fills=0,
        execution_orders=0,
        execution_quality_claimed=False,
        evidence="BTRS decisions 0; paper accounts 0; fills 0; orders 0; an empty ledger is not execution quality",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_anomaly(session: Session, operator: str, recorded_at: datetime) -> TelemetryAnomaly:
    """Store observed. The gap and the lag are facts, and no containment is run."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryAnomaly).where(TelemetryAnomaly.rule_version == ANOMALY_VERSION))
    if existing is not None:
        return existing
    paper = record_paper(session, operator, recorded_at)
    chain = session.scalar(select(TelemetryChain).where(TelemetryChain.rule_version == CHAIN_VERSION))
    if paper.state != "NOT_EVALUATED" or chain is None or chain.lag_blocks <= chain.lag_alert_blocks:
        raise ConfigError("anomaly")
    row = TelemetryAnomaly(
        rule_version=ANOMALY_VERSION,
        state="observed",
        gap_after_block=chain.gap_after_block,
        gap_blocks=chain.gap_blocks,
        lag_blocks=chain.lag_blocks,
        lag_alert_blocks=chain.lag_alert_blocks,
        change_point=None,
        containment_run=False,
        evidence=(
            f"observed gap of {chain.gap_blocks} blocks after {chain.gap_after_block}; "
            f"observed analytics lag {chain.lag_blocks} blocks above alert {chain.lag_alert_blocks}; "
            "change point empty; no containment was run"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cause(session: Session, operator: str, recorded_at: datetime) -> TelemetryCause:
    """Store hypothesized. The confirmed cause and the confidence stay empty."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryCause).where(TelemetryCause.rule_version == CAUSE_VERSION))
    if existing is not None:
        return existing
    anomaly = record_anomaly(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    error = "" if job is None or job.last_error is None else job.last_error
    if anomaly.state != "observed" or job is None or "historical_references" not in error or "://" in error:
        raise ConfigError("cause")
    row = TelemetryCause(
        rule_version=CAUSE_VERSION,
        state="hypothesized",
        confirmed_cause=None,
        confidence=None,
        contradictory_retained=True,
        error_marker="historical_references",
        evidence=(
            f"observed gap of {anomaly.gap_blocks} blocks after {anomaly.gap_after_block}; "
            "stored error marker historical_references; confirmed cause empty; confidence empty"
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


def record_impact(session: Session, operator: str, recorded_at: datetime) -> TelemetryImpact:
    """Store unresolved. The scope is the archive gap and the analytics lag."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryImpact).where(TelemetryImpact.rule_version == IMPACT_VERSION))
    if existing is not None:
        return existing
    cause = record_cause(session, operator, recorded_at)
    anomaly = session.scalar(select(TelemetryAnomaly).where(TelemetryAnomaly.rule_version == ANOMALY_VERSION))
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if cause.state != "hypothesized" or anomaly is None or accounts != 0:
        raise ConfigError("impact")
    row = TelemetryImpact(
        rule_version=IMPACT_VERSION,
        state="unresolved",
        gap_blocks=anomaly.gap_blocks,
        lag_blocks=anomaly.lag_blocks,
        paper_accounts=0,
        interrupted=False,
        evidence=(
            f"scope is the archive gap of {anomaly.gap_blocks} blocks and the analytics lag of "
            f"{anomaly.lag_blocks} blocks; paper accounts stay 0; no research operation was interrupted"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_recovery(session: Session, operator: str, recorded_at: datetime) -> TelemetryRecovery:
    """Store not_authorized. The recommendation does not repair the archive."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryRecovery).where(TelemetryRecovery.rule_version == RECOVERY_VERSION))
    if existing is not None:
        return existing
    impact = record_impact(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    if impact.state != "unresolved" or job is None or job.status != "paused":
        raise ConfigError("recovery")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        if "approval" not in str(exc):
            raise
    else:
        raise ConfigError("recovery")
    again = session.get(CollectionJob, JOB_ID)
    if again is None or str(again.cursor) != cursor or again.status != "paused":
        raise ConfigError("job")
    row = TelemetryRecovery(
        rule_version=RECOVERY_VERSION,
        state="not_authorized",
        repair_run=False,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=f"recommendation only; reactivation requires approval; job {JOB_ID} stays paused at cursor {cursor}",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_slo(session: Session, operator: str, recorded_at: datetime) -> TelemetrySlo:
    """Store NOT_EVALUATED. Existing thresholds are cited and new objectives stay empty."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetrySlo).where(TelemetrySlo.rule_version == SLO_VERSION))
    if existing is not None:
        return existing
    recovery = record_recovery(session, operator, recorded_at)
    heartbeat = int(HEARTBEAT_STALE.total_seconds())
    stall = int(CHECKPOINT_STALL.total_seconds())
    if recovery.state != "not_authorized" or heartbeat != 90 or stall != 180 or LAG_ALERT_BLOCKS != 10:
        raise ConfigError("slo")
    row = TelemetrySlo(
        rule_version=SLO_VERSION,
        state="NOT_EVALUATED",
        heartbeat_seconds=heartbeat,
        stall_seconds=stall,
        lag_alert_blocks=LAG_ALERT_BLOCKS,
        objective=None,
        error_budget=None,
        evidence=(
            f"heartbeat stale {heartbeat} seconds; checkpoint stall {stall} seconds; "
            f"lag alert {LAG_ALERT_BLOCKS} blocks; objective empty; error budget empty"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_security(session: Session, operator: str, recorded_at: datetime) -> TelemetrySecurity:
    """Store refused. A clear signing scan does not grant a tool."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetrySecurity).where(TelemetrySecurity.rule_version == SECURITY_VERSION))
    if existing is not None:
        return existing
    slo = record_slo(session, operator, recorded_at)
    offenders = signing_offenders()
    if slo.state != "NOT_EVALUATED" or offenders:
        raise ConfigError("security")
    row = TelemetrySecurity(
        rule_version=SECURITY_VERSION,
        state="refused",
        tools_granted=False,
        isolation_clear=True,
        evidence="signing scan clear; no tool was granted; no credential is stored",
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


def record_resilience(session: Session, operator: str, recorded_at: datetime) -> TelemetryResilience:
    """Store NOT_EVALUATED. No worker is stopped and no fault is injected."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TelemetryResilience).where(TelemetryResilience.rule_version == RESILIENCE_VERSION))
    if existing is not None:
        return existing
    security = record_security(session, operator, recorded_at)
    job = session.get(CollectionJob, JOB_ID)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    checkpoints = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    if security.state != "refused" or job is None or job.status != "paused" or checkpoints == 0:
        raise ConfigError("resilience")
    again = session.get(CollectionJob, JOB_ID)
    after = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    if again is None or str(again.cursor) != cursor or again.status != "paused" or after != checkpoints:
        raise ConfigError("resilience")
    row = TelemetryResilience(
        rule_version=RESILIENCE_VERSION,
        state="NOT_EVALUATED",
        fault_injected=False,
        worker_stopped=False,
        checkpoint_count=checkpoints,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=(
            f"checkpoints {checkpoints}; job {JOB_ID} stays paused at cursor {cursor}; "
            "no worker was stopped; no fault was injected"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    final = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    if final != checkpoints:
        raise ConfigError("checkpoint")
    return row
