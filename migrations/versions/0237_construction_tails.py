"""Unevaluated tail reading. No loss is invented.

Revision ID: 0237_construction_tails
Revises: 0236_construction_regimes
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionTail

revision = "0237_construction_tails"
down_revision = "0236_construction_regimes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionTail.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_tails TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_tails TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_tails_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_tails")).scalar()
    if rows:
        raise RuntimeError(f"{rows} tail rows need revision 0237_construction_tails; delete them before downgrading")
    op.drop_table("construction_tails", schema="btbs")
