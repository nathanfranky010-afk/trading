"""Read-only readiness from stored rows. READY is a check result, not a copied audit label."""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import ANOMALIES, CANDLES, CORRELATIONS, FLOWS, INGESTION, REGIMES, SCORES, TRADES, WHALES
from app.analytics.publish import ANALYSIS_STREAM, OVERVIEW_STREAM
from app.api import layout
from app.blockchain.acceptance import decoder_accepted
from app.blockchain.spec_gate import SUPPORTED_SPECS
from app.config.settings import CollectionSettings
from app.collectors.continuity import inspect_blocks, segment_containing
from app.strategy.coverage import HISTORY_STREAMS, coverage_limit
from app.workers.backfill import ARCHIVE_BATCH
from app.core.redaction import redact
from app.monitoring.freshness import inspect_freshness
from app.monitoring.incidents import collect
from app.monitoring.status import evaluate as operational_status
from app.database.models import Block, CollectionCheckpoint, CollectionJob, SystemHealth
from app.database.models.btbs import BacktestRun
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount, PaperOrder
from app.database.models.btrs import RiskDecision
from app.database.models.btss import StrategyCheckpoint, StrategySignal
from app.strategy.registry import CONSUMER

_NOTE = "Readiness is computed from stored rows. Not a blockchain transaction."
_SYSTEMS = ("BTIS", "BTAS", "BTSS", "BTBS", "BTRS", "BTPS", "BTES")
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
class Check:
    system: str
    name: str
    ready: bool
    detail: str


def evaluate(session: Session) -> list[Check]:
    """One pass over stored checkpoints. A missing row stays a failed check."""
    live = session.get(CollectionCheckpoint, INGESTION)
    block = None if live is None or live.last_block is None else session.get(Block, live.last_block)
    newest = session.scalar(select(func.max(Block.block_number)))
    sample = _latest(session, "live")
    checks = [_spec(session, live, block, newest), _freshness(live, sample)]
    fresh = checks[-1]
    checks.extend(_analytics(session, live, fresh))
    checks.extend(_strategy(session, live, fresh))
    checks.append(_backtest(session, live, fresh))
    checks.append(_decisions(session, live, fresh))
    checks.append(_paper(session, live, fresh))
    checks.append(_dry_run(session, live, fresh))
    checks.append(Check("Tests", "Integration tests", False, "No stored integration-test result."))
    return checks


def render_readiness(session: Session) -> str:
    checks = evaluate(session)
    summary = _summary(checks)
    body = layout.section("Systems", summary, _NOTE)
    checks_table = layout.section(
        "Checks",
        layout.table(
            ["System", "Check", "Result", "Stored evidence"],
            [
                [layout.text(check.system), layout.text(check.name), _mark(check.ready), layout.text(check.detail)]
                for check in checks
            ],
        ),
    ).replace("<section>", '<section id="checks">', 1)
    body += checks_table
    now = datetime.now(timezone.utc)
    body += layout.section("Operations", _operations(session, now), "Status comes from stored samples. A missing sample stays UNKNOWN.")
    body += layout.section("Freshness", _freshness_table(session, now), "A stale checkpoint stays blocked.")
    body += layout.section("Incidents", _incidents(session, now), "Current causes from stored rows. This page does not open a new incident.")
    body += layout.section("Workers", _workers(session), "The latest stored sample for each process.")
    body += _coverage(session)
    return layout.page("Readiness", body, active="/readiness", ticker=_ticker(checks))


def _coverage(session: Session) -> str:
    """Separate the stored hole from the latest contiguous segment and from each checkpoint."""
    note = (
        f"A missing height or a broken parent is not a continuous window. "
        f"Live catch-up reads {CollectionSettings().live_concurrency} heights at a time "
        f"and waits on an archive rate limit without closing the socket. "
        f"The archive range command fetches {ARCHIVE_BATCH} height at a time. "
        "RPC latency is recorded in the collector process and is not stored in the warehouse."
    )
    stored = [
        (int(number), str(block_hash), parent_hash)
        for number, block_hash, parent_hash in session.execute(
            select(Block.block_number, Block.block_hash, Block.parent_hash).order_by(Block.block_number)
        )
    ]
    found = inspect_blocks(stored)
    if not found.segments:
        body = "<p class=\"muted\">No stored block.</p>"
    else:
        latest = found.segments[-1]
        hole = "none" if not found.gaps else f"{found.gaps[0].first_missing:,} through {found.gaps[0].last_missing:,} ({found.gaps[0].count:,} heights)"
        body = layout.table(
            ["Item", "Stored evidence"],
            [
                ["Earliest blocker", layout.text(_blocker(session, found))],
                ["Older hole", layout.text(hole)],
                ["Latest segment", layout.text(f"{latest.first:,} through {latest.last:,} ({latest.count:,} blocks)")],
                ["Strategy window", layout.text(_strategy_window(session, found))],
                ["Ancestry breaks", layout.text(str(len(found.breaks)))],
            ],
        )
    body += _checkpoint_table(session)
    body += _jobs(session)
    return layout.section("Coverage", body, note)


def _strategy_window(session: Session, found) -> str:
    live = session.get(CollectionCheckpoint, "live_blocks")
    if live is None or live.last_block is None:
        return "No live_blocks checkpoint."
    segment = segment_containing(found, live.last_block)
    analytics = {
        name: None if (row := session.get(CollectionCheckpoint, name)) is None else row.last_block
        for name in HISTORY_STREAMS
    }
    if any(analytics[name] is None for name in HISTORY_STREAMS):
        return "warm-up not verified"
    if segment is None:
        return "stored head is not in a contiguous segment"
    limit = coverage_limit(live.last_block, analytics, (segment.first, segment.last))
    if limit is None:
        return "checkpoints are outside the latest segment"
    return f"through {limit:,} inside {segment.first:,}–{segment.last:,}"


def _blocker(session: Session, found) -> str:
    if found.gaps:
        gap = found.gaps[0]
        return f"stored blocks skip {gap.count:,} heights starting at {gap.first_missing:,}"
    if found.breaks:
        return f"block {found.breaks[0].block_number:,} does not descend from the previous stored hash"
    refused = [
        spec
        for spec in session.scalars(select(Block.spec_version).distinct())
        if spec is not None and not decoder_accepted(session, int(spec))
    ]
    if refused:
        return f"spec {min(refused)} has no accepted decoder"
    absent = [
        name
        for name in ("analytics_candles", "analytics_flows", "analytics_whales")
        if session.get(CollectionCheckpoint, name) is None
    ]
    if absent:
        return "checkpoint absent: " + ", ".join(absent)
    return "no coverage blocker in the stored blocks"


def _checkpoint_table(session: Session) -> str:
    rows = []
    for name in ("live_blocks", "analytics_candles", "analytics_flows", "analytics_whales"):
        row = session.get(CollectionCheckpoint, name)
        rows.append([layout.text(name), layout.number(None if row is None else row.last_block)])
    strategy = session.get(StrategyCheckpoint, CONSUMER)
    rows.append(["btss_registry", layout.number(None if strategy is None else strategy.watermark_block)])
    return layout.table(["Checkpoint", "Last block"], rows, numeric={1})


def _jobs(session: Session) -> str:
    jobs = session.scalars(select(CollectionJob).order_by(CollectionJob.id)).all()
    if not jobs:
        return "<p class=\"muted\">No collection job.</p>"
    return layout.table(
        ["Job", "Status", "Cursor", "Start", "End"],
        [
            [
                layout.text(job.id),
                layout.text(job.status),
                layout.text(job.cursor),
                layout.number(job.start_block),
                layout.number(job.end_block),
            ]
            for job in jobs
        ],
        numeric={3, 4},
    )


def _spec(session: Session, live: CollectionCheckpoint | None, block: Block | None, newest: int | None) -> Check:
    if live is None or live.last_block is None:
        return Check("BTIS", "Stored head spec", False, "No live_blocks checkpoint.")
    if block is None:
        return Check("BTIS", "Stored head spec", False, f"Stored head {live.last_block:,} has no block row.")
    if newest is not None and live.last_block != newest:
        return Check("BTIS", "Stored head spec", False, f"Stored head {live.last_block:,} is behind block {newest:,}.")
    if block.spec_version is None or not decoder_accepted(session, block.spec_version):
        shown = "withheld" if block.spec_version is None else f"{block.spec_version} has no accepted decoder"
        return Check("BTIS", "Stored head spec", False, f"Block {live.last_block:,} is spec {shown}.")
    return Check(
        "BTIS",
        "Stored head spec",
        True,
        f"Block {live.last_block:,} is spec {block.spec_version}. Decoder accepted. Quotes and dry run stay separate.",
    )


def _freshness(live: CollectionCheckpoint | None, sample: SystemHealth | None) -> Check:
    if live is None or live.last_block is None:
        return Check("BTIS", "Stored head freshness", False, "No live_blocks checkpoint.")
    if sample is None:
        return Check("BTIS", "Stored head freshness", False, "No stored live health sample.")
    if sample.finalized_height is None:
        return Check("BTIS", "Stored head freshness", False, "The latest live sample withholds finalized height.")
    if sample.finalized_height <= live.last_block:
        return Check(
            "BTIS",
            "Stored head freshness",
            True,
            f"Finalized height {sample.finalized_height:,} is at or behind stored head {live.last_block:,}.",
        )
    gap = sample.finalized_height - live.last_block
    return Check(
        "BTIS",
        "Stored head freshness",
        False,
        f"Stored head {live.last_block:,} is {gap:,} blocks behind finalized height {sample.finalized_height:,}.",
    )


def _analytics(session: Session, live: CollectionCheckpoint | None, fresh: Check) -> list[Check]:
    rows: list[Check] = []
    for stream in _ANALYTICS:
        stored = session.get(CollectionCheckpoint, stream)
        if stored is None or stored.last_block is None:
            rows.append(Check("BTAS", stream, False, _missing_stream(session, stream)))
            continue
        if live is None or live.last_block is None or stored.last_block != live.last_block:
            head = "no stored head" if live is None or live.last_block is None else f"{live.last_block:,}"
            gap = "" if live is None or live.last_block is None else f", {live.last_block - stored.last_block:,} blocks behind the stored head"
            rows.append(Check("BTAS", stream, False, f"{stream} is block {stored.last_block:,}{gap}. Stored head is {head}."))
            continue
        if stored.spec_version not in SUPPORTED_SPECS or not fresh.ready:
            reason = fresh.detail if stored.spec_version in SUPPORTED_SPECS else f"Spec {stored.spec_version} is unsupported."
            rows.append(Check("BTAS", stream, False, f"{stream} matches stored head {live.last_block:,}. {reason}"))
            continue
        rows.append(Check("BTAS", stream, True, f"{stream} matches stored head {live.last_block:,}, spec {stored.spec_version}."))
    return rows


def _strategy(session: Session, live: CollectionCheckpoint | None, fresh: Check) -> list[Check]:
    watermark = session.get(StrategyCheckpoint, CONSUMER)
    validated = _count(session, StrategySignal, StrategySignal.validation_status == "VALIDATED")
    with_expiry = _count(session, StrategySignal, StrategySignal.expires_at.is_not(None))
    enabled = _count(session, StrategySignal, StrategySignal.execution_enabled.is_(True))
    if watermark is None or watermark.watermark_block is None or live is None or live.last_block is None:
        mark = Check("BTSS", "Strategy watermark", False, "No strategy checkpoint.")
    elif watermark.watermark_block != live.last_block or not fresh.ready:
        gap = live.last_block - watermark.watermark_block
        mark = Check(
            "BTSS",
            "Strategy watermark",
            False,
            f"Strategy watermark {watermark.watermark_block:,} is {gap:,} blocks behind stored head {live.last_block:,}. {fresh.detail}",
        )
    else:
        mark = Check("BTSS", "Strategy watermark", True, f"Strategy watermark matches stored head {live.last_block:,}.")
    return [
        mark,
        Check("BTSS", "Validated signal", validated > 0 and mark.ready, f"{validated:,} signals are VALIDATED."),
        Check("BTSS", "Signal expiry", with_expiry > 0 and mark.ready, f"{with_expiry:,} signals have an expiry."),
        Check("BTSS", "execution_enabled", enabled == 0, f"{enabled:,} strategy signals have execution enabled."),
    ]


def _backtest(session: Session, live: CollectionCheckpoint | None, fresh: Check) -> Check:
    run = session.scalars(select(BacktestRun).where(BacktestRun.status == "completed").order_by(BacktestRun.id.desc()).limit(1)).first()
    enabled = _count(session, BacktestRun, BacktestRun.execution_enabled.is_(True))
    if run is None or live is None or live.last_block is None:
        return Check("BTBS", "Completed run", False, "No completed simulation reaches the stored head.")
    current = (
        run.to_block == live.last_block
        and run.spec_version in SUPPORTED_SPECS
        and run.execution_enabled is False
        and enabled == 0
        and fresh.ready
    )
    end = "withheld" if run.to_block is None else f"{run.to_block:,}"
    return Check(
        "BTBS",
        "Completed run",
        current,
        f"Latest completed run {run.id} ends at block {end}. {enabled:,} runs have execution enabled. {fresh.detail}",
    )


def _decisions(session: Session, live: CollectionCheckpoint | None, fresh: Check) -> Check:
    count = _count(session, RiskDecision)
    enabled = _count(session, RiskDecision, RiskDecision.execution_enabled.is_(True))
    at_head = 0 if live is None or live.last_block is None else _count(session, RiskDecision, RiskDecision.block_number == live.last_block)
    ready = count > 0 and at_head > 0 and enabled == 0 and fresh.ready
    if count == 0:
        detail = "No stored decision."
    else:
        detail = f"{count:,} stored decisions, {at_head:,} at the stored head. {enabled:,} have execution enabled."
    return Check("BTRS", "Risk decision", ready, detail)


def _paper(session: Session, live: CollectionCheckpoint | None, fresh: Check) -> Check:
    accounts = _count(session, PaperAccount)
    enabled = _count(session, PaperOrder, PaperOrder.execution_enabled.is_(True))
    if accounts == 0:
        return Check("BTPS", "Paper account", False, "No paper account.")
    at_head = 0
    if live is not None and live.last_block is not None:
        at_head = session.scalar(
            select(func.count())
            .select_from(PaperOrder)
            .join(StrategySignal, StrategySignal.signal_id == PaperOrder.signal_id)
            .where(StrategySignal.as_of_block == live.last_block)
        ) or 0
    return Check(
        "BTPS",
        "Paper account",
        at_head > 0 and enabled == 0 and fresh.ready,
        f"{accounts:,} paper accounts. {at_head:,} paper orders use a signal at the stored head. {enabled:,} have execution enabled.",
    )


def _dry_run(session: Session, live: CollectionCheckpoint | None, fresh: Check) -> Check:
    count = _count(session, ExecutionOrder)
    enabled = _count(session, ExecutionOrder, ExecutionOrder.execution_enabled.is_(True))
    if count == 0:
        return Check("BTES", "Dry-run order", False, "No dry-run order.")
    at_head = 0 if live is None or live.last_block is None else _count(session, ExecutionOrder, ExecutionOrder.block_number == live.last_block)
    return Check(
        "BTES",
        "Dry-run order",
        at_head > 0 and enabled == 0 and fresh.ready,
        f"{count:,} dry-run orders, {at_head:,} at the stored head. {enabled:,} have execution enabled.",
    )


def _missing_stream(session: Session, stream: str) -> str:
    sample = _latest(session, f"btas:{stream}")
    if sample is None or not sample.last_error:
        return f"No {stream} checkpoint."
    return f"No {stream} checkpoint. {redact(sample.last_error)}"


def _latest(session: Session, process: str) -> SystemHealth | None:
    return session.scalars(
        select(SystemHealth).where(SystemHealth.process == process).order_by(SystemHealth.sampled_at.desc()).limit(1)
    ).first()


def _count(session: Session, model: type, *where: object) -> int:
    statement = select(func.count()).select_from(model)
    for clause in where:
        statement = statement.where(clause)
    return int(session.scalar(statement) or 0)


def _summary(checks: list[Check]) -> str:
    cards = []
    for name in _SYSTEMS:
        owned = [check for check in checks if check.system == name]
        ready_count = sum(check.ready for check in owned)
        total = len(owned)
        width = 0 if total == 0 else int(100 * ready_count / total)
        tone = "ok" if total and ready_count == total else "bad" if ready_count == 0 else "warn"
        cards.append(
            f'<a class="sys {tone}" href="#checks" style="--w:{width}%">'
            f"<span>{html.escape(name)}</span><b>{ready_count} / {total}</b><i></i></a>"
        )
    return f'<div class="sysgrid">{"".join(cards)}</div>'


def _ticker(checks: list[Check]) -> str:
    ready_systems = 0
    for name in _SYSTEMS:
        owned = [check for check in checks if check.system == name]
        if owned and all(check.ready for check in owned):
            ready_systems += 1
    head = next((check.detail for check in checks if check.name == "Stored head spec"), "Stored head withheld")
    fresh = next((check.detail for check in checks if check.name == "Stored head freshness"), "")
    return (
        '<div class="ticker">'
        f"<span>Systems <b>{ready_systems} of {len(_SYSTEMS)}</b> ready</span>"
        f"<span>{html.escape(head)}</span>"
        f"<span>{html.escape(fresh)}</span>"
        "</div>"
    )


def _workers(session: Session) -> str:
    processes = session.scalars(select(SystemHealth.process).distinct().order_by(SystemHealth.process)).all()
    rows = []
    for process in processes:
        sample = _latest(session, process)
        if sample is None:
            continue
        rows.append(
            [
                layout.text(process),
                layout.when(sample.sampled_at),
                layout.text(sample.lag_blocks),
                layout.text(sample.database_ok),
                layout.text(sample.chain_connected),
                layout.text(None if not sample.last_error else redact(sample.last_error)),
            ]
        )
    if not rows:
        return '<p class="muted">No stored health sample.</p>'
    return layout.table(["Process", "Sampled", "Lag blocks", "Database", "Chain", "Error"], rows)


def _operations(session: Session, now: datetime) -> str:
    rows = [
        [layout.text(reading.system), _state(reading.status), layout.when(reading.source_at), layout.text(reading.detail)]
        for reading in operational_status(session, now)
    ]
    return layout.table(["System", "Status", "Evidence time", "Stored evidence"], rows)


def _freshness_table(session: Session, now: datetime) -> str:
    rows = [
        [layout.text(row.name), _state(row.status), layout.text(row.detail)]
        for row in inspect_freshness(session, now)
    ]
    return layout.table(["Check", "Status", "Stored evidence"], rows)


def _incidents(session: Session, now: datetime) -> str:
    drafts = collect(session, now)
    if not drafts:
        return '<p class="muted">No open incident.</p>'
    rows = [
        [layout.text(draft.name), layout.text(draft.severity), layout.text(draft.evidence), layout.text(draft.action)]
        for draft in drafts
    ]
    return layout.table(["Cause", "Severity", "Evidence", "Action"], rows)


def _state(status: str) -> str:
    tone = {"HEALTHY": "ok", "DEGRADED": "warn", "BLOCKED": "warn", "FAILED": "bad"}.get(status, "")
    return layout.badge(status, tone)


def _mark(ready: bool) -> str:
    return layout.badge("READY", "ok") if ready else layout.badge("blocked", "warn")
