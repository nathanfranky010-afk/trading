"""One read of the shared warehouse. Each stage names its last stored write and the gap in front of it."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Block, CollectionCheckpoint, LiquidityEstimate
from app.database.models.btbs import BacktestRun
from app.database.models.btps import PaperOrder, PaperWorker
from app.database.models.btes import ExecutionOrder
from app.database.models.btss import StrategyCheckpoint, StrategySignal


@dataclass(frozen=True)
class Stage:
    key: str
    title: str
    status: str
    last_write: str
    lag: str
    detail: str


def _lag(head: int | None, last: int | None) -> str:
    if head is None or last is None:
        return "unknown"
    return str(max(0, head - last))


def pipeline(session: Session) -> list[Stage]:
    """Collector, analytics, strategies, quotes, backtests, paper, then dry-run. execution_enabled is not read as a switch."""
    head = session.scalar(select(func.max(Block.block_number)))
    live = session.get(CollectionCheckpoint, "live_blocks")
    analytics = session.scalar(
        select(CollectionCheckpoint).where(CollectionCheckpoint.stream.like("analytics_%")).order_by(CollectionCheckpoint.updated_at.desc())
    )
    strategy = session.scalar(select(StrategyCheckpoint).order_by(StrategyCheckpoint.updated_at.desc()))
    quotes = session.scalar(select(func.max(LiquidityEstimate.block_number)))
    quote_count = session.scalar(select(func.count()).select_from(LiquidityEstimate)) or 0
    backtest = session.scalars(select(BacktestRun).order_by(BacktestRun.id.desc()).limit(1)).first()
    running = session.scalar(select(func.count()).select_from(PaperWorker).where(PaperWorker.status == "running")) or 0
    paper_order = session.scalars(select(PaperOrder).order_by(PaperOrder.id.desc()).limit(1)).first()
    dry = session.scalar(select(func.count()).select_from(ExecutionOrder)) or 0
    signals = session.scalar(select(func.count()).select_from(StrategySignal)) or 0
    live_block = None if live is None else live.last_block
    analytics_block = None if analytics is None else analytics.last_block
    strategy_block = None if strategy is None else strategy.watermark_block
    return [
        Stage("collector", "BTIS collector", "ok" if live_block else "waiting", str(live_block or "none"), _lag(head, live_block), "Writes blocks and pool rows."),
        Stage("analytics", "BTAS analytics", "ok" if analytics_block else "waiting", str(analytics_block or "none"), _lag(live_block, analytics_block), "Reads blocks. Writes features and checkpoints."),
        Stage("strategies", "BTSS strategies", "ok" if strategy_block else "waiting", str(strategy_block or "none"), _lag(live_block, strategy_block), f"{signals} stored signals. They stay unvalidated until a person validates them."),
        Stage("quotes", "Quotes", "ok" if quote_count else "waiting", str(quotes or "none"), _lag(live_block, quotes), f"{quote_count} stored quotes. Paper follow stores a missing quote for a new signal."),
        Stage("backtests", "BTBS backtests", "ok" if backtest is not None else "waiting", "none" if backtest is None else f"run {backtest.id} {backtest.status}", "n/a", "A review can point at one of these runs. The run is not an approval."),
        Stage("paper", "BTPS paper", "ok" if running else "waiting", "none" if paper_order is None else f"order {paper_order.id}", "n/a", f"{running} paper worker(s) running. Arming is a separate confirm."),
        Stage("execution", "BTES dry run", "waiting", f"{dry} orders", "n/a", "Reads paper and checkpoints as readiness. Live execution stays off."),
    ]
