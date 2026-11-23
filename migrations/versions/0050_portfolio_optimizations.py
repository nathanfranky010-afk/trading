"""Unavailable allocation methods. No solver is called.

Revision ID: 0050_portfolio_optimizations
Revises: 0049_capital_efficiency
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioOptimization

revision = "0050_portfolio_optimizations"
down_revision = "0049_capital_efficiency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioOptimization.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_optimizations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_optimizations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_optimizations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_optimizations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio optimizations need revision 0050; delete them before downgrading")
    op.drop_table("portfolio_optimizations", schema="btbs")
