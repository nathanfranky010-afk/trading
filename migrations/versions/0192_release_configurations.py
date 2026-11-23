"""Unevaluated release configuration. Production approval stays off.

Revision ID: 0192_release_configurations
Revises: 0191_release_builds
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseConfiguration

revision = "0192_release_configurations"
down_revision = "0191_release_builds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseConfiguration.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_configurations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_configurations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_configurations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_configurations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release configuration rows need revision 0192_release_configurations; delete them before downgrading")
    op.drop_table("release_configurations", schema="btbs")
