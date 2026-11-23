"""An unavailable rebalance. No trade is created.

Revision ID: 0053_portfolio_rebalances
Revises: 0052_portfolio_risk_budgets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioRebalance

revision = "0053_portfolio_rebalances"
down_revision = "0052_portfolio_risk_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioRebalance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_rebalances TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_rebalances TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_rebalances_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_rebalances")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio rebalances need revision 0053; delete them before downgrading")
    op.drop_table("portfolio_rebalances", schema="btbs")
