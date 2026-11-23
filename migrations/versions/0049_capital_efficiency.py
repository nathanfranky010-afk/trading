"""An insufficient capital-efficiency reading. No simulation loss is copied.

Revision ID: 0049_capital_efficiency
Revises: 0048_portfolio_covariances
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import CapitalEfficiency

revision = "0049_capital_efficiency"
down_revision = "0048_portfolio_covariances"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    CapitalEfficiency.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.capital_efficiency TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.capital_efficiency TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.capital_efficiency_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.capital_efficiency")).scalar()
    if rows:
        raise RuntimeError(f"{rows} capital efficiency rows need revision 0049; delete them before downgrading")
    op.drop_table("capital_efficiency", schema="btbs")
