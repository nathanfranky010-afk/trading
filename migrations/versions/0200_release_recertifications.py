"""Unknown recertification. No certificate is present.

Revision ID: 0200_release_recertifications
Revises: 0199_release_rollbacks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseRecertification

revision = "0200_release_recertifications"
down_revision = "0199_release_rollbacks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseRecertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_recertifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_recertifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_recertifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_recertifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release recertification rows need revision 0200_release_recertifications; delete them before downgrading")
    op.drop_table("release_recertifications", schema="btbs")
