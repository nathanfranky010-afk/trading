"""Unauthorized release certification. Deployment stays unauthorized.

Revision ID: 0196_release_certifications
Revises: 0195_release_gates
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseCertification

revision = "0196_release_certifications"
down_revision = "0195_release_gates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release certification rows need revision 0196_release_certifications; delete them before downgrading")
    op.drop_table("release_certifications", schema="btbs")
