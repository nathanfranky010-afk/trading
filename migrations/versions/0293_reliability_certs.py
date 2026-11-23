"""Unauthorized reliability certification. Operations are not certified.

Revision ID: 0293_reliability_certs
Revises: 0292_reliability_releases
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityCertification

revision = "0293_reliability_certs"
down_revision = "0292_reliability_releases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} reliability certification rows need revision 0293_reliability_certs; delete them before downgrading")
    op.drop_table("reliability_certifications", schema="btbs")
