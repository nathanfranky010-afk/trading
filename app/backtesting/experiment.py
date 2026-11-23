"""Open a paper experiment only from an approved review. A refusal opens nothing."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.promotion import promote
from app.core.errors import ConfigError
from app.database.models.btbs import PaperExperiment, PortfolioVersion, RebalanceDecision, ResearchApproval

RULE_VERSION = "m13-experiment-v1"


def open_experiment(
    session: Session,
    portfolio: PortfolioVersion,
    operator: str,
    observed_at: datetime,
) -> PaperExperiment:
    """Store one experiment. `promote` is the only path that opens an account."""
    if portfolio.execution_enabled:
        raise ConfigError("portfolio")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(PaperExperiment).where(PaperExperiment.portfolio_id == portfolio.id))
    if existing is not None:
        return existing
    rebalance = session.scalar(select(RebalanceDecision).where(RebalanceDecision.portfolio_id == portfolio.id))
    if rebalance is None or rebalance.trade_count != 0:
        raise ConfigError("rebalance")
    approvals = list(
        session.scalars(
            select(ResearchApproval)
            .where(ResearchApproval.dataset_id == portfolio.dataset_id)
            .order_by(ResearchApproval.hypothesis_name)
        )
    )
    approved = [row for row in approvals if row.state == "approved" and not row.execution_enabled]
    account_id = None
    state = "not_opened"
    reason = "no approved review is stored"
    if approved:
        account = promote(session, approved[0], observed_at)
        if account.execution_enabled:
            raise ConfigError("approval")
        account_id = account.account_id
        state = "opened"
        reason = approved[0].hypothesis_name
    row = PaperExperiment(
        portfolio_id=portfolio.id,
        rule_version=RULE_VERSION,
        state=state,
        reason=reason,
        intended_capital_rao=portfolio.initial_capital_rao,
        paper_account_id=account_id,
        reviews=[{"name": row.hypothesis_name, "state": row.state} for row in approvals],
        operator=operator.strip(),
        opened_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
