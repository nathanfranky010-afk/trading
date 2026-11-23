"""Send one stored buy through BTRS. A rejection posts no paper fill."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import AllocationMethod, PortfolioProposal, PortfolioVersion
from app.database.models.btss import StrategySignal
from app.risk.decision import Policy
from app.risk.paper import PaperBook, paper

RULE_VERSION = "m13-risk-v1"


def propose(session: Session, portfolio: PortfolioVersion, operator: str, observed_at: datetime) -> PortfolioProposal:
    """Reject a buy of the stored cash through the default policy. r and d stay unset."""
    if portfolio.execution_enabled:
        raise ConfigError("portfolio")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PortfolioProposal).where(PortfolioProposal.portfolio_id == portfolio.id))
    if existing is not None:
        return existing
    reviewed = session.scalar(
        select(func.count()).select_from(AllocationMethod).where(AllocationMethod.portfolio_id == portfolio.id)
    )
    if not reviewed:
        raise ConfigError("allocation")
    signal = session.scalar(
        select(StrategySignal)
        .where(StrategySignal.as_of_block == portfolio.checkpoint_block, StrategySignal.action == "BUY")
        .order_by(StrategySignal.signal_id)
        .limit(1)
    )
    if signal is None:
        raise ConfigError("signal")
    policy = Policy()
    if policy.risk_budget is not None or policy.stop_distance is not None:
        raise ConfigError("risk_budget")
    decision = paper(
        session,
        policy,
        signal.signal_id,
        PaperBook(
            evaluated_at=observed_at,
            requested_rao=portfolio.cash_rao,
            equity_rao=portfolio.initial_capital_rao,
            cash_rao=portfolio.cash_rao,
            held_alpha_rao=0,
            peak_equity_rao=portfolio.initial_capital_rao,
            returns=None,
        ),
        adjust_cash=False,
    )
    if decision.verdict != "REJECT" or decision.permitted_rao is not None or decision.execution_enabled:
        raise ConfigError("approval")
    row = PortfolioProposal(
        portfolio_id=portfolio.id,
        rule_version=RULE_VERSION,
        signal_id=signal.signal_id,
        decision_id=decision.decision_id,
        verdict=decision.verdict,
        reason=decision.reason,
        permitted_rao=None,
        operator=operator.strip(),
        proposed_at=observed_at,
        execution_enabled=False,
    )
    session.add(row)
    session.flush()
    return row
