"""Unauthorized release identity. No artifact or approver is stored.

Revision ID: 0190_release_identities
Revises: 0189_performance_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseIdentity

revision = "0190_release_identities"
down_revision = "0189_performance_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseIdentity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_identities TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_identities TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_identities_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_identities")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release identity rows need revision 0190; delete them before downgrading")
    op.drop_table("release_identities", schema="btbs")
