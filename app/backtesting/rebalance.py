"""Compare a book with its stored weights. Identical weights store no trade and no fee."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain.parse import FEE_RATE_DENOMINATOR, fee_matches
from app.backtesting.portfolio import shares
from app.core.errors import ConfigError
from app.database.models.btas import LiquidityEstimate
from app.database.models.btbs import PortfolioProposal, PortfolioVersion, PortfolioWeight, RebalanceDecision

POLICY_VERSION = "m13-rebalance-v1"


def fee_identity(gross_rao: int, fee_rate: int) -> int:
    """`gross_input_rao * fee_rate // 65535`. The rate is the caller's stored rate."""
    if gross_rao < 0 or fee_rate < 0:
        raise ConfigError("invalid_fee")
    fee = gross_rao * fee_rate // FEE_RATE_DENOMINATOR
    if not fee_matches(gross_rao, fee, fee_rate):
        raise ConfigError("invalid_fee")
    return fee


def require_quote(session: Session, lifecycle_id: int, block_number: int, size_rao: int) -> None:
    """A trade needs a stored quote. A missing row rejects, and no impact is computed."""
    row = session.scalar(
        select(LiquidityEstimate)
        .where(
            LiquidityEstimate.lifecycle_id == lifecycle_id,
            LiquidityEstimate.block_number == block_number,
            LiquidityEstimate.direction == "tao_to_alpha",
            LiquidityEstimate.size_rao == size_rao,
        )
        .limit(1)
    )
    if row is None or row.output_rao is None or row.fee_rao is None:
        raise ConfigError("no_quote")


def decide(session: Session, portfolio: PortfolioVersion, operator: str, observed_at: datetime) -> RebalanceDecision:
    """Store an unchanged decision when the stored weights match the cash policy."""
    if portfolio.execution_enabled:
        raise ConfigError("portfolio")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(RebalanceDecision).where(
            RebalanceDecision.portfolio_id == portfolio.id,
            RebalanceDecision.policy_version == POLICY_VERSION,
        )
    )
    if existing is not None:
        return existing
    proposal = session.scalar(select(PortfolioProposal).where(PortfolioProposal.portfolio_id == portfolio.id))
    if proposal is None or proposal.verdict != "REJECT":
        raise ConfigError("proposal")
    stored = tuple(
        session.scalars(
            select(PortfolioWeight).where(PortfolioWeight.portfolio_id == portfolio.id).order_by(PortfolioWeight.name)
        )
    )
    actual = tuple((row.name, row.basis_points) for row in stored)
    if actual != tuple(sorted(shares(tuple(portfolio.selected_names)))):
        raise ConfigError("weight")
    row = RebalanceDecision(
        portfolio_id=portfolio.id,
        policy_version=POLICY_VERSION,
        decision="unchanged",
        drift_basis_points=0,
        turnover_names=0,
        trade_count=0,
        fee_rao=None,
        price_impact=None,
        operator=operator.strip(),
        decided_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
