"""Unauthorized release rollout. No unit is installed.

Revision ID: 0197_release_rollouts
Revises: 0196_release_certifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseRollout

revision = "0197_release_rollouts"
down_revision = "0196_release_certifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseRollout.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_rollouts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_rollouts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_rollouts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_rollouts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release rollout rows need revision 0197_release_rollouts; delete them before downgrading")
    op.drop_table("release_rollouts", schema="btbs")
