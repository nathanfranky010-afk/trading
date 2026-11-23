"""Unauthorized portfolio certification. No portfolio is certified.

Revision ID: 0239_construction_certifications
Revises: 0238_construction_stability
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionCertification

revision = "0239_construction_certifications"
down_revision = "0238_construction_stability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio certification rows need revision 0239_construction_certifications; delete them before downgrading")
    op.drop_table("construction_certifications", schema="btbs")
