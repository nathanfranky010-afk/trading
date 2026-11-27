"""Operational status from stored samples and checkpoints. A missing sample is not a running process."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import ANOMALIES, CANDLES, CORRELATIONS, FLOWS, INGESTION, REGIMES, SCORES, TRADES, WHALES
from app.analytics.publish import ANALYSIS_STREAM, OVERVIEW_STREAM
from app.blockchain.acceptance import decoder_accepted
from app.blockchain.spec_gate import SUPPORTED_SPECS
from app.database.models import Block, CollectionCheckpoint, OperationalStatus, SystemHealth
from app.database.models.btbs import BacktestRun
from app.database.models.btes import ExecutionCheckpoint, ExecutionOrder
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision
from app.database.models.btss import StrategyCheckpoint, StrategySignal
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE, LAG_ALERT_BLOCKS
from app.strategy.registry import CONSUMER

SYSTEMS = ("BTIS", "BTAS", "BTSS", "BTBS", "BTRS", "BTPS", "BTES")
STATUSES = frozenset({"HEALTHY", "DEGRADED", "BLOCKED", "FAILED", "UNKNOWN"})
_ANALYTICS = (
    TRADES,
    CANDLES,
    FLOWS,
    WHALES,
    ANOMALIES,
    "analytics_liquidity",
    OVERVIEW_STREAM,
    ANALYSIS_STREAM,
    REGIMES,
    CORRELATIONS,
    SCORES,
)


@dataclass(frozen=True)
class Reading:
    system: str
    status: str
    source_at: datetime | None
    detail: str


def evaluate(session: Session, now: datetime) -> list[Reading]:
    """One status per system. source_at is the stored row that decided it."""
    live = session.get(CollectionCheckpoint, INGESTION)
    sample = _latest(session, "live")
    readings = [
        _chain(session, now, live, sample),
        _analytics(session, now, live),
        _strategy(session, now, live),
        _backtest(session),
        _risk(session, live),
        _paper(session),
        _dry_run(session),
    ]
    return readings


def save(session: Session, readings: list[Reading], observed_at: datetime) -> int:
    """Insert one row per reading. execution_enabled stays false."""
    for reading in readings:
        if reading.system not in SYSTEMS or reading.status not in STATUSES:
            raise ValueError(reading.system)
        session.add(
            OperationalStatus(
                system=reading.system,
                status=reading.status,
                source_at=reading.source_at,
                observed_at=observed_at,
                detail=reading.detail,
                execution_enabled=False,
            )
        )
    session.flush()
    return len(readings)


def _chain(session: Session, now: datetime, live: CollectionCheckpoint | None, sample: SystemHealth | None) -> Reading:
    if sample is None and (live is None or live.updated_at is None):
        return Reading("BTIS", "UNKNOWN", None, "No live sample and no live checkpoint time.")
    if sample is None:
        assert live is not None and live.updated_at is not None
        if now - live.updated_at > CHECKPOINT_STALL:
            return Reading("BTIS", "BLOCKED", live.updated_at, "No live sample. The live checkpoint is older than 3 minutes.")
        return Reading("BTIS", "UNKNOWN", live.updated_at, "No live sample.")
    if sample.last_error and sample.last_error.startswith("RuntimeUnsupported"):
        return Reading("BTIS", "BLOCKED", sample.sampled_at, sample.last_error)
    if sample.last_error:
        return Reading("BTIS", "FAILED", sample.sampled_at, sample.last_error)
    if sample.chain_connected is False:
        return Reading("BTIS", "BLOCKED", sample.sampled_at, "The live sample recorded no chain connection.")
    if now - sample.sampled_at > HEARTBEAT_STALE:
        age = int((now - sample.sampled_at).total_seconds())
        return Reading("BTIS", "BLOCKED", sample.sampled_at, f"The live sample is {age} s old.")
    if live is None or live.updated_at is None or now - live.updated_at > CHECKPOINT_STALL:
        return Reading("BTIS", "BLOCKED", sample.sampled_at, "The live checkpoint is missing or older than 3 minutes.")
    block = None if live.last_block is None else session.get(Block, live.last_block)
    if block is None or block.spec_version is None or not decoder_accepted(session, block.spec_version):
        shown = "withheld" if block is None or block.spec_version is None else str(block.spec_version)
        return Reading("BTIS", "BLOCKED", sample.sampled_at, f"Stored head spec is {shown}.")
    if sample.lag_blocks is None:
        return Reading("BTIS", "UNKNOWN", sample.sampled_at, "The live sample withholds lag.")
    if sample.lag_blocks > LAG_ALERT_BLOCKS:
        return Reading("BTIS", "DEGRADED", sample.sampled_at, f"The live sample lag is {sample.lag_blocks} blocks.")
    return Reading("BTIS", "HEALTHY", sample.sampled_at, f"The live sample lag is {sample.lag_blocks} blocks.")


def _analytics(session: Session, now: datetime, live: CollectionCheckpoint | None) -> Reading:
    missing: list[str] = []
    behind: list[str] = []
    newest: datetime | None = None
    for stream in _ANALYTICS:
        stored = session.get(CollectionCheckpoint, stream)
        sample = _latest(session, f"btas:{stream}")
        stamp = stored.updated_at if stored is not None else None
        if sample is not None and (stamp is None or sample.sampled_at > stamp):
            stamp = sample.sampled_at
        if stamp is not None and (newest is None or stamp > newest):
            newest = stamp
        if sample is not None and sample.last_error and sample.last_error.startswith("processing_failed"):
            return Reading("BTAS", "FAILED", sample.sampled_at, sample.last_error)
        if sample is not None and sample.last_error and "unsupported_runtime" in sample.last_error:
            return Reading("BTAS", "BLOCKED", sample.sampled_at, sample.last_error)
        if stored is None or stored.last_block is None:
            missing.append(stream)
        elif live is None or live.last_block is None or stored.last_block != live.last_block:
            behind.append(stream)
    if newest is None:
        return Reading("BTAS", "UNKNOWN", None, "No analytics checkpoint and no analytics sample.")
    if missing or behind:
        return Reading("BTAS", "BLOCKED", newest, _analytics_detail(missing, behind, live))
    if now - newest > HEARTBEAT_STALE:
        return Reading("BTAS", "BLOCKED", newest, "The newest analytics evidence is older than 90 seconds.")
    return Reading("BTAS", "HEALTHY", newest, "Analytics checkpoints match the stored head.")


def _strategy(session: Session, now: datetime, live: CollectionCheckpoint | None) -> Reading:
    mark = session.get(StrategyCheckpoint, CONSUMER)
    sample = _latest(session, "strategies")
    if mark is None or mark.updated_at is None:
        return Reading("BTSS", "UNKNOWN", None if sample is None else sample.sampled_at, "No strategy checkpoint.")
    if sample is not None and sample.last_error:
        return Reading("BTSS", "FAILED", sample.sampled_at, sample.last_error)
    validated = int(session.scalar(select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "VALIDATED")) or 0)
    with_expiry = int(session.scalar(select(func.count()).select_from(StrategySignal).where(StrategySignal.expires_at.is_not(None))) or 0)
    stale = sample is None or now - sample.sampled_at > HEARTBEAT_STALE
    behind = live is None or live.last_block is None or mark.watermark_block != live.last_block
    if stale or behind or validated == 0 or with_expiry == 0:
        return Reading(
            "BTSS",
            "BLOCKED",
            mark.updated_at,
            f"Strategy watermark {mark.watermark_block}. {validated} signals are VALIDATED. {with_expiry} have an expiry.",
        )
    return Reading("BTSS", "HEALTHY", mark.updated_at, f"Strategy watermark matches stored head {live.last_block}.")


def _backtest(session: Session) -> Reading:
    run = session.scalars(select(BacktestRun).order_by(BacktestRun.id.desc()).limit(1)).first()
    if run is not None and run.status == "failed":
        return Reading("BTBS", "FAILED", run.completed_at or run.started_at, f"Run {run.id} failed.")
    if run is None:
        return Reading("BTBS", "UNKNOWN", None, "No backtest run and no backtest sample.")
    return Reading("BTBS", "UNKNOWN", run.completed_at or run.started_at, f"Run {run.id} is {run.status}. No backtest sample is stored.")


def _risk(session: Session, live: CollectionCheckpoint | None) -> Reading:
    mark = session.get(StrategyCheckpoint, CONSUMER)
    enabled = int(session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.execution_enabled.is_(True))) or 0)
    count = int(session.scalar(select(func.count()).select_from(RiskDecision)) or 0)
    if enabled:
        return Reading("BTRS", "FAILED", None if mark is None else mark.updated_at, f"{enabled} decisions have execution enabled.")
    if mark is None or mark.updated_at is None:
        return Reading("BTRS", "UNKNOWN", None, "No strategy checkpoint for a risk decision.")
    if count == 0 or live is None or mark.watermark_block != live.last_block:
        return Reading("BTRS", "BLOCKED", mark.updated_at, "No current risk decision is stored.")
    return Reading("BTRS", "HEALTHY", mark.updated_at, f"{count} risk decisions are stored at the strategy watermark.")


def _paper(session: Session) -> Reading:
    account = session.scalars(select(PaperAccount).order_by(PaperAccount.id.desc()).limit(1)).first()
    if account is None:
        return Reading("BTPS", "UNKNOWN", None, "No paper sample and no paper account.")
    return Reading("BTPS", "UNKNOWN", account.opened_at, "A paper account is stored. No paper sample is stored.")


def _dry_run(session: Session) -> Reading:
    point = session.get(ExecutionCheckpoint, 1)
    failed = session.scalars(select(ExecutionOrder).where(ExecutionOrder.state == "FAILED").limit(1)).first()
    if failed is not None:
        return Reading("BTES", "FAILED", None if point is None else point.updated_at, f"Dry-run order {failed.order_key} is FAILED.")
    unsupported = session.scalars(
        select(ExecutionOrder).where(ExecutionOrder.spec_version.is_not(None), ExecutionOrder.spec_version.not_in(SUPPORTED_SPECS)).limit(1)
    ).first()
    if unsupported is not None:
        return Reading("BTES", "BLOCKED", None if point is None else point.updated_at, f"Dry-run order {unsupported.order_key} is an unsupported spec.")
    if point is not None and point.halted:
        return Reading("BTES", "BLOCKED", point.updated_at, "The dry-run checkpoint is halted.")
    if point is None and session.scalars(select(ExecutionOrder.order_key).limit(1)).first() is None:
        return Reading("BTES", "UNKNOWN", None, "No dry-run sample and no dry-run order.")
    return Reading("BTES", "UNKNOWN", None if point is None else point.updated_at, "A dry-run row is stored. No dry-run sample is stored.")


def _analytics_detail(missing: list[str], behind: list[str], live: CollectionCheckpoint | None) -> str:
    head = "no stored head" if live is None or live.last_block is None else f"stored head {live.last_block}"
    parts = [f"Missing checkpoints: {', '.join(missing)}."] if missing else []
    if behind:
        parts.append(f"Behind {head}: {', '.join(behind)}.")
    return " ".join(parts)


def _latest(session: Session, process: str) -> SystemHealth | None:
    return session.scalars(
        select(SystemHealth).where(SystemHealth.process == process).order_by(SystemHealth.sampled_at.desc()).limit(1)
    ).first()
