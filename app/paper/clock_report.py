"""Read-only receipt audit, including fills written before the execution-clock migration."""

from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION
from app.database.models import Block
from app.database.models.btps import PaperFill, PaperOrder
from app.database.models.btss import StrategyRun, StrategySignal, StrategyVersion
from app.paper.pricing import CLOCK_VERSION, QUOTE_BLOCK_TOLERANCE, QUOTE_WINDOW


def _classification(row) -> str:
    if row.block_time is None or row.evaluated_at is None or row.as_of is None:
        return "missing_clock"
    if row.block_time < max(row.evaluated_at, row.as_of):
        return "price_before_signal"
    evidence = row.evidence
    if evidence is None:
        return "legacy_without_receipt"
    try:
        available, quoted, admitted, deadline, published, activated, approved, price_at = (
            datetime.fromisoformat(evidence[key]) for key in
            ("available_at", "quoted_at", "admitted_at", "deadline", "published_at", "validated_at", "approved_at", "block_time")
        )
        if (evidence["clock"] == CLOCK_VERSION and evidence["quote_model"] == MODEL_VERSION
                and evidence["signal_block"] == row.as_of_block and evidence["fill_block"] == row.block_number
                and evidence["block_hash"] == row.block_hash and price_at == row.block_time
                and row.as_of_block <= row.block_number and published == row.evaluated_at
                and max(published, activated, approved, row.as_of) <= available <= price_at <= quoted <= admitted < deadline
                and deadline <= price_at + QUOTE_WINDOW * (QUOTE_BLOCK_TOLERANCE + 1)
                and row.expires_at is not None and admitted < row.expires_at):
            return "timed_receipt"
    except (KeyError, TypeError, ValueError):
        pass
    return "inconsistent_receipt"


def clock_report(session: Session, account_id: int) -> dict:
    # to_jsonb(row) returns a missing key on a pre-0361 store without referencing a nonexistent column.
    evidence = func.jsonb_extract_path(func.to_jsonb(PaperFill.__table__.table_valued()), "execution_evidence", type_=JSONB)
    statement = (
        select(PaperFill.block_number, Block.block_time, Block.block_hash, StrategyRun.evaluated_at,
               StrategySignal.as_of, StrategySignal.as_of_block, StrategySignal.expires_at, StrategyVersion.strategy_id,
               evidence.label("evidence"))
        .select_from(PaperFill).join(PaperOrder, PaperFill.order_id == PaperOrder.id)
        .outerjoin(StrategySignal, StrategySignal.signal_id == PaperOrder.signal_id)
        .outerjoin(StrategyRun, StrategyRun.id == StrategySignal.run_id)
        .outerjoin(StrategyVersion, StrategyVersion.id == StrategySignal.version_id)
        .outerjoin(Block, Block.block_number == PaperFill.block_number)
        .where(PaperOrder.account_id == account_id)
    )
    totals = Counter()
    strategies = defaultdict(Counter)
    for row in session.execute(statement.execution_options(yield_per=1000)):
        classification = _classification(row)
        totals[classification] += 1
        strategies[row.strategy_id or "unknown"][classification] += 1
    return {"account_id": account_id, "as_of": session.scalar(select(func.now())).isoformat(),
            "fills": sum(totals.values()), "counts": dict(totals), "by_signal_strategy": dict(strategies)}
