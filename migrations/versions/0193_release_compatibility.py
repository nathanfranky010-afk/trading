"""Unevaluated release compatibility. The measured gap stays visible.

Revision ID: 0193_release_compatibility
Revises: 0192_release_configurations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseCompatibility

revision = "0193_release_compatibility"
down_revision = "0192_release_configurations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseCompatibility.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_compatibility TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_compatibility TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_compatibility_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_compatibility")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release compatibility rows need revision 0193_release_compatibility; delete them before downgrading")
    op.drop_table("release_compatibility", schema="btbs")
