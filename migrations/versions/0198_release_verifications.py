"""Unknown post-deployment verification. A stored sample is not healthy.

Revision ID: 0198_release_verifications
Revises: 0197_release_rollouts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseVerification

revision = "0198_release_verifications"
down_revision = "0197_release_rollouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseVerification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_verifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_verifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_verifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_verifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release verification rows need revision 0198_release_verifications; delete them before downgrading")
    op.drop_table("release_verifications", schema="btbs")
