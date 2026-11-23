"""Unauthorized monitoring certification. No monitor is certified.

Revision ID: 0252_adaptive_certifications
Revises: 0251_adaptive_reallocations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveCertification

revision = "0252_adaptive_certifications"
down_revision = "0251_adaptive_reallocations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring certification rows need revision 0252_adaptive_certifications; delete them before downgrading")
    op.drop_table("adaptive_certifications", schema="btbs")
