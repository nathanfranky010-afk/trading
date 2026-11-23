"""Unverified release build. A pin is not a reproducible artifact.

Revision ID: 0191_release_builds
Revises: 0190_release_identities
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseBuild

revision = "0191_release_builds"
down_revision = "0190_release_identities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseBuild.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_builds TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_builds TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_builds_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_builds")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release build rows need revision 0191_release_builds; delete them before downgrading")
    op.drop_table("release_builds", schema="btbs")
