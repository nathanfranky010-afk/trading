"""Unauthorized release rollback. No authority is revived.

Revision ID: 0199_release_rollbacks
Revises: 0198_release_verifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseRollback

revision = "0199_release_rollbacks"
down_revision = "0198_release_verifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseRollback.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_rollbacks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_rollbacks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_rollbacks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_rollbacks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release rollback rows need revision 0199_release_rollbacks; delete them before downgrading")
    op.drop_table("release_rollbacks", schema="btbs")
