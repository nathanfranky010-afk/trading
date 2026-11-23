"""A refused portfolio risk budget. No approving decision is written.

Revision ID: 0052_portfolio_risk_budgets
Revises: 0051_portfolio_liquidity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioRiskBudget

revision = "0052_portfolio_risk_budgets"
down_revision = "0051_portfolio_liquidity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioRiskBudget.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_risk_budgets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_risk_budgets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_risk_budgets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_risk_budgets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio risk budgets need revision 0052; delete them before downgrading")
    op.drop_table("portfolio_risk_budgets", schema="btbs")
