"""Failed liquidity allocation. A stored zero is not a cost.

Revision ID: 0233_construction_liquidity
Revises: 0232_construction_budgets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionLiquidity

revision = "0233_construction_liquidity"
down_revision = "0232_construction_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionLiquidity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_liquidity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_liquidity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_liquidity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_liquidity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} liquidity rows need revision 0233_construction_liquidity; delete them before downgrading")
    op.drop_table("construction_liquidity", schema="btbs")
