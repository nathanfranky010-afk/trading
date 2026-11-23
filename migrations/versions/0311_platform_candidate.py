"""Unauthorized release candidate. The candidate is not frozen.

Revision ID: 0311_platform_candidate
Revises: 0310_platform_requirements
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformCandidate

revision = "0311_platform_candidate"
down_revision = "0310_platform_requirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformCandidate.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_candidates TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_candidates TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_candidates_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_candidates")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_candidates rows need revision 0311_platform_candidate; delete them before downgrading")
    op.drop_table("platform_candidates", schema="btbs")
