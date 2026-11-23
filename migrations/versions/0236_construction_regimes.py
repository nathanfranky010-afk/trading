"""Unevaluated regime reading. No label is written.

Revision ID: 0236_construction_regimes
Revises: 0235_construction_turnovers
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionRegime

revision = "0236_construction_regimes"
down_revision = "0235_construction_turnovers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionRegime.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_regimes TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_regimes TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_regimes_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_regimes")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime rows need revision 0236_construction_regimes; delete them before downgrading")
    op.drop_table("construction_regimes", schema="btbs")
