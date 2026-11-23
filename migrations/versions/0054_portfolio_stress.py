"""An unobserved stress reading. No synthetic path is stored as a chain event.

Revision ID: 0054_portfolio_stress
Revises: 0053_portfolio_rebalances
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioStress

revision = "0054_portfolio_stress"
down_revision = "0053_portfolio_rebalances"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio stress rows need revision 0054; delete them before downgrading")
    op.drop_table("portfolio_stress", schema="btbs")
