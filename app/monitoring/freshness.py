"""Freshness and lineage from stored rows. A stale checkpoint stays a blocked check."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.analytics.pipeline import CORRELATIONS, INGESTION, REGIMES, SCORES
from app.blockchain.acceptance import accepted_spec_versions
from app.database.models import Block, CollectionCheckpoint, SubnetLifecycle, SystemHealth
from app.database.models.btps import PaperAccount, PaperOrder
from app.database.models.btrs import RiskDecision
from app.database.models.btss import StrategyCheckpoint, StrategySignal
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE, LAG_ALERT_BLOCKS
from app.monitoring.status import _ANALYTICS, _latest
from app.strategy.registry import CONSUMER


@dataclass(frozen=True)
class Freshness:
    name: str
    status: str
    source_at: datetime | None
    detail: str


def inspect_freshness(session: Session, now: datetime) -> list[Freshness]:
    """Read-only checks. Nothing here advances a checkpoint or fills a gap."""
    live = session.get(CollectionCheckpoint, INGESTION)
    sample = _latest(session, "live")
    source = None if live is None else live.updated_at
    return [
        _window(session, source),
        _duplicates(session, source),
        _parents(session, source),
        _chain(now, live, sample),
        _checkpoint_blocks(session, source),
        _analytics_lag(session, live, source),
        _dependencies(session, source),
        _signal_lineage(session, source),
        _signal_freshness(session, live, source),
        _risk_expiry(session, source),
        _paper(session, live),
        _runtime(session, source),
    ]


def _window(session: Session, source: datetime | None) -> Freshness:
    lowest = session.scalar(select(func.min(Block.block_number)))
    highest = session.scalar(select(func.max(Block.block_number)))
    count = int(session.scalar(select(func.count()).select_from(Block)) or 0)
    if count == 0 or lowest is None or highest is None:
        return Freshness("stored_window", "UNKNOWN", source, "No stored block.")
    missing = int(highest - lowest + 1 - count)
    status = "HEALTHY" if missing == 0 else "BLOCKED"
    return Freshness("stored_window", status, source, f"{missing} block numbers are missing between {lowest} and {highest}.")


def _duplicates(session: Session, source: datetime | None) -> Freshness:
    grouped = select(Block.block_hash).group_by(Block.block_hash).having(func.count() > 1).subquery()
    count = int(session.scalar(select(func.count()).select_from(grouped)) or 0)
    status = "HEALTHY" if count == 0 else "FAILED"
    return Freshness("duplicate_hashes", status, source, f"{count} block hashes are duplicated.")


def _parents(session: Session, source: datetime | None) -> Freshness:
    previous = aliased(Block)
    mismatched = int(
        session.scalar(
            select(func.count())
            .select_from(Block)
            .join(previous, previous.block_number == Block.block_number - 1)
            .where(Block.parent_hash.is_distinct_from(previous.block_hash))
        )
        or 0
    )
    minimum = session.scalar(select(func.min(Block.block_number)))
    missing_parent = 0
    if minimum is not None:
        missing_parent = int(
            session.scalar(
                select(func.count()).select_from(Block).where(Block.block_number > minimum, Block.parent_hash.is_(None))
            )
            or 0
        )
    status = "HEALTHY" if mismatched == 0 and missing_parent == 0 else "BLOCKED"
    return Freshness("parent_links", status, source, f"{mismatched} parent hashes differ. {missing_parent} blocks after the first have no parent.")


def _chain(now: datetime, live: CollectionCheckpoint | None, sample: SystemHealth | None) -> Freshness:
    if sample is None or live is None or live.last_block is None or live.updated_at is None:
        return Freshness("chain_freshness", "UNKNOWN", None, "No live sample or no live checkpoint.")
    gap = None if sample.finalized_height is None else sample.finalized_height - live.last_block
    age = now - sample.sampled_at
    stall = now - live.updated_at
    detail = (
        f"Live sample is {int(age.total_seconds())} s old. Checkpoint is {int(stall.total_seconds())} s old. "
        f"Sample lag is {sample.lag_blocks}. Finalized height is {gap} blocks from the stored head."
    )
    if age > HEARTBEAT_STALE or stall > CHECKPOINT_STALL:
        return Freshness("chain_freshness", "BLOCKED", sample.sampled_at, detail)
    if sample.lag_blocks is None or gap is None:
        return Freshness("chain_freshness", "UNKNOWN", sample.sampled_at, detail)
    if sample.lag_blocks > LAG_ALERT_BLOCKS or gap > LAG_ALERT_BLOCKS:
        return Freshness("chain_freshness", "DEGRADED", sample.sampled_at, detail)
    return Freshness("chain_freshness", "HEALTHY", sample.sampled_at, detail)


def _checkpoint_blocks(session: Session, source: datetime | None) -> Freshness:
    rows = session.scalars(select(CollectionCheckpoint)).all()
    missing = [
        row.stream
        for row in rows
        if row.last_block is None or session.get(Block, row.last_block) is None
    ]
    status = "HEALTHY" if rows and not missing else "BLOCKED" if rows else "UNKNOWN"
    detail = "Every checkpoint block is stored." if not missing else f"Checkpoint blocks are missing for {', '.join(missing)}."
    if not rows:
        detail = "No collection checkpoint."
    return Freshness("checkpoint_blocks", status, source, detail)


def _analytics_lag(session: Session, live: CollectionCheckpoint | None, source: datetime | None) -> Freshness:
    if live is None or live.last_block is None:
        return Freshness("analytics_lag", "UNKNOWN", source, "No stored head.")
    behind = []
    for stream in _ANALYTICS:
        stored = session.get(CollectionCheckpoint, stream)
        if stored is None or stored.last_block is None:
            behind.append(f"{stream} has no checkpoint")
        elif stored.last_block != live.last_block:
            behind.append(f"{stream} is {live.last_block - stored.last_block} blocks behind")
    if behind:
        return Freshness("analytics_lag", "BLOCKED", source, "; ".join(behind) + ".")
    return Freshness("analytics_lag", "HEALTHY", source, "Analytics checkpoints match the stored head.")


def _dependencies(session: Session, source: datetime | None) -> Freshness:
    missing = []
    for stream in (REGIMES, CORRELATIONS, SCORES):
        stored = session.get(CollectionCheckpoint, stream)
        if stored is None or stored.last_block is None:
            sample = _latest(session, f"btas:{stream}")
            reason = "no checkpoint" if sample is None or not sample.last_error else sample.last_error
            missing.append(f"{stream}: {reason}")
    if missing:
        return Freshness("analytical_dependencies", "BLOCKED", source, " ".join(missing))
    return Freshness("analytical_dependencies", "HEALTHY", source, "Regime, correlation, and score checkpoints are stored.")


def _signal_lineage(session: Session, source: datetime | None) -> Freshness:
    mark = session.get(StrategyCheckpoint, CONSUMER)
    orphan = int(
        session.scalar(
            select(func.count())
            .select_from(StrategySignal)
            .where(~select(Block.block_number).where(Block.block_number == StrategySignal.as_of_block).exists())
        )
        or 0
    )
    mismatch = int(
        session.scalar(
            select(func.count())
            .select_from(StrategySignal)
            .join(SubnetLifecycle, SubnetLifecycle.id == StrategySignal.lifecycle_id)
            .where(SubnetLifecycle.netuid != StrategySignal.netuid)
        )
        or 0
    )
    beyond = 0
    if mark is not None and mark.watermark_block is not None:
        beyond = int(
            session.scalar(
                select(func.count()).select_from(StrategySignal).where(StrategySignal.as_of_block > mark.watermark_block)
            )
            or 0
        )
    status = "HEALTHY" if orphan == 0 and mismatch == 0 and beyond == 0 else "BLOCKED"
    return Freshness(
        "signal_lineage",
        status,
        source,
        f"{orphan} signals have no stored block. {mismatch} netuids differ. {beyond} are past the strategy watermark.",
    )


def _signal_freshness(session: Session, live: CollectionCheckpoint | None, source: datetime | None) -> Freshness:
    mark = session.get(StrategyCheckpoint, CONSUMER)
    unvalidated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status != "VALIDATED")
        )
        or 0
    )
    no_expiry = int(session.scalar(select(func.count()).select_from(StrategySignal).where(StrategySignal.expires_at.is_(None))) or 0)
    if mark is None or mark.watermark_block is None or live is None or live.last_block is None:
        return Freshness("signal_freshness", "UNKNOWN", source, "No strategy watermark or no stored head.")
    gap = live.last_block - mark.watermark_block
    if gap or unvalidated or no_expiry:
        return Freshness(
            "signal_freshness",
            "BLOCKED",
            source,
            f"Strategy watermark is {gap} blocks behind the stored head. {unvalidated} signals are not VALIDATED. {no_expiry} have no expiry.",
        )
    return Freshness("signal_freshness", "HEALTHY", source, "Strategy watermark matches the stored head.")


def _risk_expiry(session: Session, source: datetime | None) -> Freshness:
    decisions = int(session.scalar(select(func.count()).select_from(RiskDecision)) or 0)
    no_expiry = int(session.scalar(select(func.count()).select_from(StrategySignal).where(StrategySignal.expires_at.is_(None))) or 0)
    if decisions == 0:
        return Freshness("risk_expiry", "BLOCKED", source, f"No stored decision. {no_expiry} signals have no expiry.")
    return Freshness("risk_expiry", "HEALTHY", source, f"{decisions} risk decisions are stored.")


def _paper(session: Session, live: CollectionCheckpoint | None) -> Freshness:
    account = session.scalars(select(PaperAccount).order_by(PaperAccount.id.desc()).limit(1)).first()
    if account is None:
        return Freshness("paper_freshness", "UNKNOWN", None, "No paper account.")
    orders = int(session.scalar(select(func.count()).select_from(PaperOrder).where(PaperOrder.account_id == account.id)) or 0)
    if live is None or live.last_block is None:
        return Freshness("paper_freshness", "UNKNOWN", account.opened_at, "No stored head for the paper account.")
    return Freshness("paper_freshness", "BLOCKED", account.opened_at, f"Paper account {account.id} has {orders} orders. No paper sample is stored.")


def _runtime(session: Session, source: datetime | None) -> Freshness:
    allowed = accepted_spec_versions(session)
    outside = int(
        session.scalar(
            select(func.count())
            .select_from(Block)
            .where(Block.spec_version.is_(None) | Block.spec_version.not_in(allowed))
        )
        or 0
    )
    status = "HEALTHY" if outside == 0 else "BLOCKED"
    return Freshness("runtime", status, source, f"{outside} stored blocks have a missing or unsupported spec.")
