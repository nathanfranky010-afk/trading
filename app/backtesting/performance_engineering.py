"""Record performance readings. A missing measurement stays empty."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import column, func, literal, select, table
from sqlalchemy.orm import Session

from app.analytics.pipeline import ANOMALIES, CANDLES, FLOWS, INGESTION, TRADES, WHALES
from app.analytics.publish import ANALYSIS_STREAM, OVERVIEW_STREAM
from app.backtesting.dataset import LIQUIDITY
from app.backtesting.certification import signing_offenders
from app.collectors.blocks.catchup import BATCH as CATCHUP_BATCH
from app.collectors.historical.blocks import BATCH as RANGE_BATCH
from app.config.loader import project_root
from app.config.settings import BtbsSettings
from app.core.errors import ConfigError
from app.database.models import Block, BlockchainEvent, CollectionCheckpoint, CollectionJob, TechnicalIndicator, TradingFeature
from app.database.models.btbs import (
    BacktestRun,
    PerformanceAssurance,
    PerformanceBacktest,
    PerformanceCost,
    PerformanceDecision,
    PerformanceFeature,
    PerformanceForecast,
    PerformanceIngestion,
    PerformanceLoad,
    PerformanceProfile,
    PerformanceRegression,
    PerformanceRequirement,
    PerformanceSchedule,
    PerformanceStorage,
)
from app.database.locks import role_lock
from app.database.models.btss import StrategyCheckpoint
from app.workers.analytics import LOCK as ANALYTICS_LOCK
from app.workers.backfill import RANGE_LOCK
from app.workers.live import LOCK as LIVE_LOCK
from app.database.models.btps import PaperAccount, PaperFill, PaperOrder
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE, LAG_ALERT_BLOCKS

REQUIREMENTS_VERSION = "m29-requirements-v1"
PROFILE_VERSION = "m29-profile-v1"
STORAGE_VERSION = "m29-storage-v1"
INGESTION_VERSION = "m29-ingestion-v1"
FEATURES_VERSION = "m29-features-v1"
BACKTEST_VERSION = "m29-backtest-v1"
SCHEDULE_VERSION = "m29-schedule-v1"
DECISIONS_VERSION = "m29-decisions-v1"
FORECAST_VERSION = "m29-forecast-v1"
COST_VERSION = "m29-cost-v1"
REGRESSION_VERSION = "m29-regression-v1"
LOAD_VERSION = "m29-load-v1"
ASSURANCE_VERSION = "m29-assurance-v1"
JOB_ID = 109
ANALYTICS_STREAMS = (
    ANOMALIES,
    CANDLES,
    FLOWS,
    LIQUIDITY,
    OVERVIEW_STREAM,
    ANALYSIS_STREAM,
    TRADES,
    WHALES,
)
STRATEGY_CONSUMER = "btss_registry"
SCHEMAS = ("auth", "btis", "btss", "btbs", "btrs", "btps", "btes")


def _operator(operator: str) -> str:
    if not operator.strip():
        raise ConfigError("operator")
    return operator.strip()


def _gap(session: Session) -> tuple[int, int]:
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    if len(gaps) != 1:
        raise ConfigError("gap")
    return gaps[0]


def _one_commit_per_block(path: str) -> bool:
    source = (project_root() / path).read_text(encoding="utf-8")
    loop = source.split("for bundle in bundles:", 1)
    return len(loop) == 2 and "session.commit()" in loop[1]


def _guard(session: Session) -> None:
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    if accounts != 0 or validated != 0:
        raise ConfigError("performance")


def record_requirements(session: Session, operator: str, recorded_at: datetime) -> PerformanceRequirement:
    """Store NOT_EVALUATED. Existing alert thresholds are cited. New objectives stay empty."""
    name = _operator(operator)
    existing = session.scalar(
        select(PerformanceRequirement).where(PerformanceRequirement.rule_version == REQUIREMENTS_VERSION)
    )
    if existing is not None:
        return existing
    _guard(session)
    heartbeat = int(HEARTBEAT_STALE.total_seconds())
    stall = int(CHECKPOINT_STALL.total_seconds())
    if heartbeat != 90 or stall != 180 or LAG_ALERT_BLOCKS != 10:
        raise ConfigError("requirements")
    row = PerformanceRequirement(
        rule_version=REQUIREMENTS_VERSION,
        state="NOT_EVALUATED",
        heartbeat_seconds=heartbeat,
        checkpoint_stall_seconds=stall,
        lag_alert_blocks=LAG_ALERT_BLOCKS,
        latency_objective=None,
        throughput_objective=None,
        cpu_objective=None,
        memory_objective=None,
        storage_objective=None,
        evidence=(
            "heartbeat 90 seconds; checkpoint stall 180 seconds; lag alert 10 blocks; "
            "latency, throughput, cpu, memory, and storage objectives empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_profile(session: Session, operator: str, recorded_at: datetime) -> PerformanceProfile:
    """Store NOT_EVALUATED. No percentile is invented and no fixture block is fabricated."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceProfile).where(PerformanceProfile.rule_version == PROFILE_VERSION))
    if existing is not None:
        return existing
    requirements = record_requirements(session, operator, recorded_at)
    installed = session.scalar(select(func.to_regclass(literal("pg_stat_statements"))))
    timing = session.scalar(select(func.current_setting(literal("track_io_timing"))))
    if requirements.state != "NOT_EVALUATED" or installed is not None or timing != "off":
        raise ConfigError("profile")
    row = PerformanceProfile(
        rule_version=PROFILE_VERSION,
        state="NOT_EVALUATED",
        statements_installed=False,
        track_io_timing=False,
        p50=None,
        p95=None,
        p99=None,
        fixture_count=None,
        baseline_hash=None,
        evidence="pg_stat_statements absent; track_io_timing off; percentiles, fixture count, and baseline hash empty",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _setting(session: Session, name: str) -> tuple[str, str | None]:
    settings = table("pg_settings", column("name"), column("setting"), column("unit"))
    raw = session.scalar(select(settings.c.setting).where(settings.c.name == name))
    unit = session.scalar(select(settings.c.unit).where(settings.c.name == name))
    if raw is None:
        raise ConfigError("storage")
    return str(raw), None if unit is None else str(unit)


def _largest(session: Session) -> tuple[str, str, int]:
    relations = table(
        "pg_class",
        column("oid"),
        column("relname"),
        column("relnamespace"),
        column("relkind"),
    )
    namespaces = table("pg_namespace", column("oid"), column("nspname"))
    size = func.pg_total_relation_size(relations.c.oid)
    joined = relations.join(namespaces, namespaces.c.oid == relations.c.relnamespace)
    where = (relations.c.relkind == "r", namespaces.c.nspname.in_(SCHEMAS))
    largest = session.scalar(select(func.max(size)).select_from(joined).where(*where))
    schema = session.scalar(
        select(namespaces.c.nspname).select_from(joined).where(*where, size == largest).limit(1)
    )
    name = session.scalar(
        select(relations.c.relname)
        .select_from(joined)
        .where(*where, namespaces.c.nspname == schema, size == largest)
        .limit(1)
    )
    if largest is None or schema is None or name is None:
        raise ConfigError("storage")
    return str(schema), str(name), int(largest)


def record_storage(session: Session, operator: str, recorded_at: datetime) -> PerformanceStorage:
    """Store NOT_EVALUATED. Sizes are read. No index, analyze, or buffer setting is changed."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceStorage).where(PerformanceStorage.rule_version == STORAGE_VERSION))
    if existing is not None:
        return existing
    profile = record_profile(session, operator, recorded_at)
    database_bytes = session.scalar(select(func.pg_database_size(func.current_database())))
    schema, relation, largest = _largest(session)
    indexes = table("pg_index", column("indexrelid"))
    classes = table("pg_class", column("oid"), column("relnamespace"))
    namespaces = table("pg_namespace", column("oid"), column("nspname"))
    index_count = int(
        session.scalar(
            select(func.count())
            .select_from(
                indexes.join(classes, classes.c.oid == indexes.c.indexrelid).join(
                    namespaces, namespaces.c.oid == classes.c.relnamespace
                )
            )
            .where(namespaces.c.nspname.in_(SCHEMAS))
        )
        or 0
    )
    stats = table("pg_stat_user_tables", column("last_analyze"))
    visible = int(session.scalar(select(func.count()).select_from(stats)) or 0)
    analyzed = int(
        session.scalar(select(func.count()).select_from(stats).where(stats.c.last_analyze.is_not(None))) or 0
    )
    buffers, unit = _setting(session, "shared_buffers")
    if (
        profile.state != "NOT_EVALUATED"
        or database_bytes is None
        or int(database_bytes) <= 0
        or largest <= 0
        or index_count <= 0
        or visible <= 0
        or analyzed != 0
        or unit != "8kB"
        or int(buffers) <= 0
    ):
        raise ConfigError("storage")
    row = PerformanceStorage(
        rule_version=STORAGE_VERSION,
        state="NOT_EVALUATED",
        database_bytes=int(database_bytes),
        largest_schema=schema,
        largest_relation=relation,
        largest_bytes=largest,
        index_count=index_count,
        shared_buffers_8kb=int(buffers),
        analyze_present=False,
        index_created=False,
        shared_buffers_changed=False,
        evidence=(
            f"database {int(database_bytes)} bytes; largest relation {schema}.{relation} is {largest} bytes; "
            f"indexes {index_count}; shared buffers {buffers} pages of 8 kB; "
            "analyze timestamp absent; no index was created; shared buffers were not changed"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_ingestion_capacity(session: Session, operator: str, recorded_at: datetime) -> PerformanceIngestion:
    """Store FAIL. The measured gap stays visible and throughput stays empty."""
    name = _operator(operator)
    existing = session.scalar(
        select(PerformanceIngestion).where(PerformanceIngestion.rule_version == INGESTION_VERSION)
    )
    if existing is not None:
        return existing
    storage = record_storage(session, operator, recorded_at)
    after_block, missing = _gap(session)
    job = session.get(CollectionJob, JOB_ID)
    jobs = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    if (
        storage.state != "NOT_EVALUATED"
        or CATCHUP_BATCH != 24
        or RANGE_BATCH != 24
        or not _one_commit_per_block("app/collectors/blocks/catchup.py")
        or not _one_commit_per_block("app/collectors/historical/blocks.py")
        or missing <= 0
        or jobs != 1
        or job is None
        or job.status != "paused"
        or not cursor
    ):
        raise ConfigError("ingestion")
    evidence = (
        f"gap of {missing} blocks after {after_block}; throughput empty; "
        f"batch 24; one commit per block; job {JOB_ID} stays paused at cursor {cursor}"
    )
    if "://" in evidence:
        raise ConfigError("evidence")
    row = PerformanceIngestion(
        rule_version=INGESTION_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        throughput=None,
        batch_size=24,
        commits_per_block=1,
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


def record_feature_performance(session: Session, operator: str, recorded_at: datetime) -> PerformanceFeature:
    """Store NOT_EVALUATED. The pending window is counted and the analytics pass is not run."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceFeature).where(PerformanceFeature.rule_version == FEATURES_VERSION))
    if existing is not None:
        return existing
    ingestion = record_ingestion_capacity(session, operator, recorded_at)
    marks = [session.get(CollectionCheckpoint, stream) for stream in ANALYTICS_STREAMS]
    live = session.get(CollectionCheckpoint, INGESTION)
    strategy = session.get(StrategyCheckpoint, STRATEGY_CONSUMER)
    if (
        ingestion.state != "FAIL"
        or live is None
        or live.last_block is None
        or strategy is None
        or strategy.watermark_block is None
        or any(mark is None or mark.last_block is None for mark in marks)
    ):
        raise ConfigError("features")
    stored = {int(mark.last_block) for mark in marks}
    if len(stored) != 1:
        raise ConfigError("features")
    mark = stored.pop()
    pending_blocks = int(live.last_block) - mark
    counted = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.block_number > mark)) or 0
    )
    events = int(
        session.scalar(
            select(func.count()).select_from(BlockchainEvent).where(BlockchainEvent.block_number > mark)
        )
        or 0
    )
    features = int(session.scalar(select(func.count()).select_from(TradingFeature)) or 0)
    indicators = int(session.scalar(select(func.count()).select_from(TechnicalIndicator)) or 0)
    if (
        pending_blocks <= 0
        or counted != pending_blocks
        or events <= 0
        or features != 0
        or indicators != 0
        or int(strategy.watermark_block) != mark
    ):
        raise ConfigError("features")
    row = PerformanceFeature(
        rule_version=FEATURES_VERSION,
        state="NOT_EVALUATED",
        pending_blocks=pending_blocks,
        pending_events=events,
        feature_rows=0,
        indicator_rows=0,
        duration_seconds=None,
        pipeline_ran=False,
        evidence=(
            f"pending blocks {pending_blocks}; pending events {events}; "
            "feature rows 0; indicator rows 0; duration empty; the analytics pass was not run"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_backtest_performance(session: Session, operator: str, recorded_at: datetime) -> PerformanceBacktest:
    """Store NOT_EVALUATED. Completed runs are counted. No run is started."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceBacktest).where(PerformanceBacktest.rule_version == BACKTEST_VERSION))
    if existing is not None:
        return existing
    features = record_feature_performance(session, operator, recorded_at)
    runs = list(session.scalars(select(BacktestRun).order_by(BacktestRun.id)))
    settings = BtbsSettings()
    if (
        features.state != "NOT_EVALUATED"
        or len(runs) != 2
        or any(run.status != "completed" or run.execution_enabled or run.result_is_performance for run in runs)
        or settings.quote_concurrency != 1
    ):
        raise ConfigError("backtest")
    row = PerformanceBacktest(
        rule_version=BACKTEST_VERSION,
        state="NOT_EVALUATED",
        completed_runs=2,
        claims_performance=False,
        quote_concurrency=1,
        wall_seconds=None,
        parallel_equivalence=None,
        run_started=False,
        evidence="completed runs 2; result is not a performance claim; quote concurrency default 1; wall time empty; no run was started",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_schedule(session: Session, operator: str, recorded_at: datetime) -> PerformanceSchedule:
    """Store not_authorized. Advisory locks are cited. No worker is started."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceSchedule).where(PerformanceSchedule.rule_version == SCHEDULE_VERSION))
    if existing is not None:
        return existing
    backtest = record_backtest_performance(session, operator, recorded_at)
    if (
        backtest.state != "NOT_EVALUATED"
        or LIVE_LOCK != "live_blocks"
        or RANGE_LOCK != "backfill_range"
        or ANALYTICS_LOCK != "analytics"
        or role_lock is None
    ):
        raise ConfigError("schedule")
    row = PerformanceSchedule(
        rule_version=SCHEDULE_VERSION,
        state="not_authorized",
        concurrency=None,
        memory_budget=None,
        cpu_budget=None,
        timeout_seconds=None,
        worker_started=False,
        locks_present=True,
        evidence=(
            "advisory locks live_blocks, backfill_range, and analytics are present; "
            "concurrency, memory, cpu, and timeout empty; no worker was started"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def record_decision_performance(session: Session, operator: str, recorded_at: datetime) -> PerformanceDecision:
    """Store NOT_EVALUATED. Risk and paper rows stay empty. Latency stays empty."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceDecision).where(PerformanceDecision.rule_version == DECISIONS_VERSION))
    if existing is not None:
        return existing
    schedule = record_schedule(session, operator, recorded_at)
    decisions = _count(session, RiskDecision)
    orders = _count(session, PaperOrder)
    fills = _count(session, PaperFill)
    accounts = _count(session, PaperAccount)
    if schedule.state != "not_authorized" or decisions != 0 or orders != 0 or fills != 0 or accounts != 0:
        raise ConfigError("decisions")
    row = PerformanceDecision(
        rule_version=DECISIONS_VERSION,
        state="NOT_EVALUATED",
        risk_decisions=0,
        paper_orders=0,
        paper_fills=0,
        paper_accounts=0,
        latency=None,
        evidence="risk decisions 0; paper orders 0; paper fills 0; paper accounts 0; latency empty",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_forecast(session: Session, operator: str, recorded_at: datetime) -> PerformanceForecast:
    """Store NOT_EVALUATED. The measured size is cited. No growth band is invented."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceForecast).where(PerformanceForecast.rule_version == FORECAST_VERSION))
    if existing is not None:
        return existing
    decisions = record_decision_performance(session, operator, recorded_at)
    storage = session.scalar(select(PerformanceStorage).where(PerformanceStorage.rule_version == STORAGE_VERSION))
    if decisions.state != "NOT_EVALUATED" or storage is None or storage.database_bytes <= 0:
        raise ConfigError("forecast")
    row = PerformanceForecast(
        rule_version=FORECAST_VERSION,
        state="NOT_EVALUATED",
        observed_bytes=storage.database_bytes,
        forecast=None,
        lower_band=None,
        upper_band=None,
        evidence=(
            f"observed database {storage.database_bytes} bytes; "
            "forecast, lower band, and upper band empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_cost(session: Session, operator: str, recorded_at: datetime) -> PerformanceCost:
    """Store unverified. No infrastructure price is read or stored."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceCost).where(PerformanceCost.rule_version == COST_VERSION))
    if existing is not None:
        return existing
    forecast = record_forecast(session, operator, recorded_at)
    source = (project_root() / "app" / "database" / "models" / "btbs.py").read_text(encoding="utf-8")
    if forecast.state != "NOT_EVALUATED" or "learned_impact IS NULL" not in source:
        raise ConfigError("cost")
    row = PerformanceCost(
        rule_version=COST_VERSION,
        state="unverified",
        price=None,
        unit_cost=None,
        price_source=False,
        evidence="no infrastructure price is stored; learning costs are not a price source; unit cost empty",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_regression(session: Session, operator: str, recorded_at: datetime) -> PerformanceRegression:
    """Store unknown. No baseline exists, so no regression and no healthy state is stored."""
    name = _operator(operator)
    existing = session.scalar(
        select(PerformanceRegression).where(PerformanceRegression.rule_version == REGRESSION_VERSION)
    )
    if existing is not None:
        return existing
    cost = record_cost(session, operator, recorded_at)
    profile = session.scalar(select(PerformanceProfile).where(PerformanceProfile.rule_version == PROFILE_VERSION))
    if cost.state != "unverified" or profile is None or profile.p95 is not None or profile.baseline_hash is not None:
        raise ConfigError("regression")
    row = PerformanceRegression(
        rule_version=REGRESSION_VERSION,
        state="unknown",
        baseline=None,
        regression_declared=False,
        healthy=False,
        evidence="baseline empty; no regression was declared; missing telemetry stays unknown",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_load(session: Session, operator: str, recorded_at: datetime) -> PerformanceLoad:
    """Store not_run. A clear signing scan is not a load test."""
    name = _operator(operator)
    existing = session.scalar(select(PerformanceLoad).where(PerformanceLoad.rule_version == LOAD_VERSION))
    if existing is not None:
        return existing
    regression = record_regression(session, operator, recorded_at)
    offenders = signing_offenders()
    if regression.state != "unknown" or offenders:
        raise ConfigError("load")
    row = PerformanceLoad(
        rule_version=LOAD_VERSION,
        state="not_run",
        scan_clear=True,
        stress_run=False,
        injection_run=False,
        evidence="signing scan clear; stress was not run; a clear scan is not a load test",
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_performance_assurance(session: Session, operator: str, recorded_at: datetime) -> PerformanceAssurance:
    """Store not_authorized. The research database is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(
        select(PerformanceAssurance).where(PerformanceAssurance.rule_version == ASSURANCE_VERSION)
    )
    if existing is not None:
        return existing
    load = record_load(session, operator, recorded_at)
    if load.state != "not_run" or load.stress_run:
        raise ConfigError("assurance")
    row = PerformanceAssurance(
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
