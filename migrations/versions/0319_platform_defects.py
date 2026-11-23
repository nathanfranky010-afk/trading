"""Unauthorized platform remediation. The blockers stay open.

Revision ID: 0319_platform_defects
Revises: 0318_platform_security
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformDefect

revision = "0319_platform_defects"
down_revision = "0318_platform_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformDefect.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_defects TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_defects TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_defects_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_defects")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_defects rows need revision 0319_platform_defects; delete them before downgrading")
    op.drop_table("platform_defects", schema="btbs")
