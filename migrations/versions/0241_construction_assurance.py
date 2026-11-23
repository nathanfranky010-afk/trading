"""Unauthorized portfolio assurance. No portfolio is certified.

Revision ID: 0241_construction_assurance
Revises: 0240_construction_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionAssurance

revision = "0241_construction_assurance"
down_revision = "0240_construction_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio assurance rows need revision 0241; delete them before downgrading")
    op.drop_table("construction_assurance", schema="btbs")
