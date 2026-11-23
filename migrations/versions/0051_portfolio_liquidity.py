"""An unapplied liquidity reading. A stored impact of zero is not a measurement.

Revision ID: 0051_portfolio_liquidity
Revises: 0050_portfolio_optimizations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioLiquidity

revision = "0051_portfolio_liquidity"
down_revision = "0050_portfolio_optimizations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioLiquidity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_liquidity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_liquidity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_liquidity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_liquidity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio liquidity rows need revision 0051; delete them before downgrading")
    op.drop_table("portfolio_liquidity", schema="btbs")
