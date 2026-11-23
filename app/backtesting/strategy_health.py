"""Record strategy health from the paper journal. An empty journal stays insufficient."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.baseline import MIN_CLOSED_TRADES
from app.backtesting.metrics import measure
from app.backtesting.robustness import NOTE, describe
from app.core.errors import ConfigError
from app.database.models.btbs import StrategyHealth
from app.database.models.btps import PaperEntry

RULE_VERSION = "m17-health-v1"


def record_health(session: Session, operator: str, observed_at: datetime) -> StrategyHealth:
    """Store one insufficient reading. Run 82 is not read, and no CUSUM is computed."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StrategyHealth).where(StrategyHealth.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if journal != 0:
        raise ConfigError("journal")
    report = measure(())
    sample = describe((), initial_tao_rao=0, extra_fee_tao_rao=None, trades=(), reserve_tao_rao=None)
    if (
        sample.closed_trades != 0
        or sample.closed_trades >= MIN_CLOSED_TRADES
        or sample.note != NOTE
        or report.net_pnl_tao_rao is not None
        or report.max_drawdown_tao_rao is not None
        or report.volatility is not None
        or report.sharpe is not None
        or report.sortino is not None
        or report.fees_tao_rao is not None
        or report.turnover is not None
    ):
        raise ConfigError("health")
    row = StrategyHealth(
        rule_version=RULE_VERSION,
        status="INSUFFICIENT_DATA",
        closed_trades=sample.closed_trades,
        min_closed_trades=MIN_CLOSED_TRADES,
        journal_entries=journal,
        net_pnl_tao_rao=None,
        max_drawdown_tao_rao=None,
        volatility=None,
        sharpe=None,
        sortino=None,
        fees_tao_rao=None,
        turnover=None,
        copied_run_id=None,
        cusum=None,
        evidence=(
            f"journal {journal}; closed trades {sample.closed_trades}; floor {MIN_CLOSED_TRADES}; "
            "net P&L empty; drawdown empty; volatility empty; Sharpe empty; fees empty; turnover empty; "
            "run 82 is not drift; CUSUM unavailable"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
