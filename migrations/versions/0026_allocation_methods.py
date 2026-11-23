"""Allocation methods for a stored book. Upstream weights are unchanged.

Revision ID: 0026_allocation_methods
Revises: 0025_portfolio_versions
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AllocationMethod

revision = "0026_allocation_methods"
down_revision = "0025_portfolio_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AllocationMethod.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.allocation_methods TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.allocation_methods TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.allocation_methods_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.allocation_methods")).scalar()
    if rows:
        raise RuntimeError(f"{rows} allocation methods need revision 0026; delete them before downgrading")
    op.drop_table("allocation_methods", schema="btbs")
