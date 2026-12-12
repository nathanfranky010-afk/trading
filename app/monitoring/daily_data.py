"""Point-in-time warehouse evidence for a UTC desktop report. No status writers."""

from datetime import timedelta

from sqlalchemy import func, select

from app.analytics.pipeline import HEALTH_PREFIX, INDICATORS
from app.database.models import Block, CollectionCheckpoint, LiquidityEstimate, SystemHealth
from app.database.models.btss import SignalHistory, StrategyCheckpoint, StrategyRun, StrategySignal
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE
from app.monitoring.status import _ANALYTICS
from app.strategy.registry import CONSUMER

STREAMS = (*_ANALYTICS, INDICATORS)
WAREHOUSE_METRICS = (
    "finalized_chain_head", "collector_committed_head", "collector_lag_blocks", "observed_blocks", "missing_interior_blocks",
    "missing_between_sampled_heads", "delayed_block_observations", "observed_quotes", "stale_quotes", "signals_generated", "signals_validated",
    "failed_database_samples", *(stream + "_checkpoint_lag_blocks" for stream in (*STREAMS, "strategies")),
)


def reading(value, source):
    return {"value": value, "source": source}


def live_sample(session, end):
    return session.scalar(select(SystemHealth).where(
        SystemHealth.process == "live", SystemHealth.sampled_at < end,
    ).order_by(SystemHealth.sampled_at.desc()).limit(1))


def finalized_head(sample, end):
    if (sample is not None and timedelta(0) <= end - sample.sampled_at <= HEARTBEAT_STALE
            and sample.chain_connected is True and not sample.last_error and sample.database_ok is True):
        return sample.finalized_height
    return None


def _checkpoint(session, end, process, row, height_attr, key):
    sample = session.scalar(select(SystemHealth).where(
        SystemHealth.process == process, SystemHealth.sampled_at < end,
    ).order_by(SystemHealth.sampled_at.desc()).limit(1))
    if row is not None and row.updated_at is not None and row.updated_at < end:
        if sample is None or row.updated_at >= sample.sampled_at:
            return getattr(row, height_attr), f"{row.__table__.fullname}({key},updated_at={row.updated_at.isoformat()})"
    source = f"btis.system_health({process},latest sampled_at < end)"
    if sample is None:
        return None, source
    return sample.committed_height, f"{source}={sample.sampled_at.isoformat()}"


def chain_readings(session, end):
    live = live_sample(session, end)
    head = finalized_head(live, end)
    live_source = "btis.system_health(live,latest sampled_at < end)"
    if live is not None:
        live_source += "=" + live.sampled_at.isoformat()
    committed = live.committed_height if head is not None else None
    return {
        "finalized_chain_head": reading(head, live_source),
        "collector_committed_head": reading(committed, live_source),
        "collector_lag_blocks": reading(live.lag_blocks if head is not None else None, live_source),
    }


def warehouse_period(session, start, end):
    metrics = chain_readings(session, end)
    committed = metrics["collector_committed_head"]["value"]
    live_source = metrics["collector_committed_head"]["source"]
    checks = [(stream, HEALTH_PREFIX + stream, session.get(CollectionCheckpoint, stream), "last_block", stream) for stream in STREAMS]
    checks.append(("strategies", "strategies", session.get(StrategyCheckpoint, CONSUMER), "watermark_block", CONSUMER))
    for name, process, row, column, key in checks:
        height, source = _checkpoint(session, end, process, row, column, key)
        lag = committed - height if committed is not None and height is not None and height <= committed else None
        metrics[name + "_checkpoint_lag_blocks"] = reading(lag, [live_source, source])

    # Numeric holes strictly inside the observed height interval; silence isn't zero missing blocks.
    count, low, high, delayed = session.execute(select(
        func.count(), func.min(Block.block_number), func.max(Block.block_number),
        func.count().filter(Block.inserted_at - Block.block_time > CHECKPOINT_STALL),
    ).where(Block.block_time >= start, Block.block_time < end, Block.inserted_at < end)).one()
    source = "btis.blocks(block_time in period,inserted_at < end); observed height interval"
    metrics["observed_blocks"] = reading(count, source)
    metrics["missing_interior_blocks"] = reading(high - low + 1 - count if count else None, [source, low, high])
    metrics["delayed_block_observations"] = reading(delayed if count else None, source + "; arrival delay > 180s")
    # An interior span alone misses an entirely absent prefix or suffix. Only compare
    # against independently observed finalized heights, never the warehouse's own max.
    previous = live_sample(session, start)
    left, right = finalized_head(previous, start), metrics["finalized_chain_head"]["value"]
    missing = None
    if left is not None and right is not None and right >= left:
        observed = session.scalar(select(func.count()).select_from(Block).where(
            Block.block_number > left, Block.block_number <= right, Block.block_time < end, Block.inserted_at < end,
        ))
        missing = right - left - observed
    metrics["missing_between_sampled_heads"] = reading(missing, {
        "source": "btis.blocks: height in (left,right], block_time and inserted_at < end",
        "left": left, "left_live_sample": previous.sampled_at.isoformat() if previous else None,
        "right": right, "right_live_sample": live_source,
    })
    total, stale = session.execute(select(func.count(), func.count().filter(LiquidityEstimate.stale)).where(
        LiquidityEstimate.quoted_at >= start, LiquidityEstimate.quoted_at < end,
    )).one()
    source = "btis.liquidity_estimates(quoted_at in period); retained quote keys"
    metrics["observed_quotes"] = reading(total, source)
    metrics["stale_quotes"] = reading(stale if total else None, source + "; stale=true")
    signals = session.scalar(select(func.count()).select_from(StrategySignal).join(StrategyRun).where(
        StrategyRun.evaluated_at >= start, StrategyRun.evaluated_at < end,
    ))
    validations = session.scalar(select(func.count(func.distinct(SignalHistory.signal_id))).where(
        SignalHistory.state == "ACTIVE", SignalHistory.reason.startswith("validated by "),
        SignalHistory.effective_at >= start, SignalHistory.effective_at < end,
    ))
    metrics["signals_generated"] = reading(signals, "btss.strategy_signals joined by run_id to strategy_runs.evaluated_at in period")
    metrics["signals_validated"] = reading(validations, "btss.signal_history(effective_at in period,state=ACTIVE,reason prefix 'validated by '); distinct signal_id")
    measured, failures = session.execute(select(func.count(SystemHealth.database_ok),
                                                func.count().filter(SystemHealth.database_ok.is_(False))).where(
        SystemHealth.sampled_at >= start, SystemHealth.sampled_at < end,
    )).one()
    metrics["failed_database_samples"] = reading(failures if measured else None, "btis.system_health(sampled_at in period,database_ok not null)")
    beats = {}
    for role in ("live", "analytics", "strategies"):
        process = SystemHealth.process == role
        if role == "analytics":
            process = process | SystemHealth.process.startswith(HEALTH_PREFIX)
        query = select(SystemHealth.process, SystemHealth.sampled_at).where(
            process, SystemHealth.sampled_at < end, SystemHealth.last_error.is_(None), SystemHealth.database_ok.is_(True),
        )
        if role == "live":
            query = query.where(SystemHealth.chain_connected.is_(True), SystemHealth.finalized_height.is_not(None))
        row = session.execute(query.order_by(SystemHealth.sampled_at.desc(), SystemHealth.process).limit(1)).first()
        if row:
            beats[role] = {"at": row.sampled_at.isoformat(), "source": f"btis.system_health({row.process},{row.sampled_at.isoformat()})"}
    return metrics, beats


def differences(now, prior):
    """Only integer measurements can have a delta. Never subtract a missing observation."""
    result = {}
    for name in sorted(now.keys() | prior.keys()):
        a, b = now.get(name, {}).get("value"), prior.get(name, {}).get("value")
        result[name] = a - b if type(a) is int and type(b) is int else None
    return result
