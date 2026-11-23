"""Unrun portfolio stress test. A clear scan is not a portfolio stress test.

Revision ID: 0240_construction_stress
Revises: 0239_construction_certifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionStress

revision = "0240_construction_stress"
down_revision = "0239_construction_certifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio stress rows need revision 0240; delete them before downgrading")
    op.drop_table("construction_stress", schema="btbs")
