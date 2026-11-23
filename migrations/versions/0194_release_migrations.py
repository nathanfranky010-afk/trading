"""Unauthorized release migration. Production is not migrated.

Revision ID: 0194_release_migrations
Revises: 0193_release_compatibility
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseMigration

revision = "0194_release_migrations"
down_revision = "0193_release_compatibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseMigration.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_migrations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_migrations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_migrations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_migrations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release migration rows need revision 0194_release_migrations; delete them before downgrading")
    op.drop_table("release_migrations", schema="btbs")
