"""Unauthorized turnover reading. No account is opened.

Revision ID: 0235_construction_turnovers
Revises: 0234_construction_concentration
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionTurnover

revision = "0235_construction_turnovers"
down_revision = "0234_construction_concentration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionTurnover.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_turnovers TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_turnovers TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_turnovers_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_turnovers")).scalar()
    if rows:
        raise RuntimeError(f"{rows} turnover rows need revision 0235_construction_turnovers; delete them before downgrading")
    op.drop_table("construction_turnovers", schema="btbs")
