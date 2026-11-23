"""Unauthorized concentration reading. Risk is not overridden.

Revision ID: 0234_construction_concentration
Revises: 0233_construction_liquidity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionConcentration

revision = "0234_construction_concentration"
down_revision = "0233_construction_liquidity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionConcentration.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_concentration TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_concentration TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_concentration_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_concentration")).scalar()
    if rows:
        raise RuntimeError(f"{rows} concentration rows need revision 0234_construction_concentration; delete them before downgrading")
    op.drop_table("construction_concentration", schema="btbs")
