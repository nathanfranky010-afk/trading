"""One analytics checkpoint walk. The ingestion checkpoint is read and never written.

Indicator values are not computed here. `app.analytics.pipeline` publishes them
on the same `btas.schedule_seconds` cadence, after the 5-minute spot candles.
"""

from __future__ import annotations

import resource
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import CollectionCheckpoint, SystemHealth

INGESTION_STREAM = "live_blocks"
ANALYSIS_STREAM = "btas_analysis"
PROCESS = "analytics"


class AnalysisInterrupted(Exception):
    """The pass stopped before the ingestion height. The completed block stays checkpointed."""


@dataclass(frozen=True)
class RunBudget:
    blocks_processed: int
    elapsed_seconds: Decimal
    ingestion_block: int | None
    analysis_block: int | None
    rss_bytes: int


def run_pass(session: Session, *, stop_after: int | None = None) -> RunBudget:
    """Advance `btas_analysis` through blocks already stored in `live_blocks`.

    `schedule_seconds` is not read here. An unset schedule does not become a sleep interval.
    """
    started = time.perf_counter()
    ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
    ingestion_block = None if ingestion is None else ingestion.last_block
    analysis = session.get(CollectionCheckpoint, ANALYSIS_STREAM)
    analysis_block = 0 if analysis is None or analysis.last_block is None else analysis.last_block
    processed = 0
    interrupted = False
    if ingestion_block is not None and analysis_block < ingestion_block:
        for block in range(analysis_block + 1, ingestion_block + 1):
            if stop_after is not None and processed >= stop_after:
                interrupted = True
                break
            analysis = _remember(session, analysis, block)
            analysis_block = block
            processed += 1
            session.flush()
    elapsed = Decimal(str(time.perf_counter() - started))
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    lag = None if ingestion_block is None else ingestion_block - analysis_block
    session.add(
        SystemHealth(
            process=PROCESS,
            sampled_at=datetime.now(timezone.utc),
            chain_connected=False,
            finalized_height=ingestion_block,
            committed_height=None if analysis is None and processed == 0 else analysis_block,
            lag_blocks=lag,
            database_ok=True,
            cpu_ratio=None,
            rss_bytes=rss,
            last_error="AnalysisInterrupted" if interrupted else None,
        )
    )
    if ingestion is not None:
        session.flush()
        stored = session.get(CollectionCheckpoint, INGESTION_STREAM)
        if stored is None or stored.last_block != ingestion_block:
            raise RuntimeError("analytics pass changed the ingestion checkpoint")
    if interrupted:
        raise AnalysisInterrupted
    return RunBudget(processed, elapsed, ingestion_block, None if analysis_block == 0 and analysis is None else analysis_block, rss)


def _remember(session: Session, current: CollectionCheckpoint | None, block: int) -> CollectionCheckpoint:
    if current is None:
        current = CollectionCheckpoint(stream=ANALYSIS_STREAM, last_block=block, updated_at=datetime.now(timezone.utc))
        session.add(current)
        return current
    current.last_block = block
    current.updated_at = datetime.now(timezone.utc)
    return current
