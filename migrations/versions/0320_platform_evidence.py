"""Unverified platform evidence. No package is exported.

Revision ID: 0320_platform_evidence
Revises: 0319_platform_defects
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformEvidence

revision = "0320_platform_evidence"
down_revision = "0319_platform_defects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformEvidence.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_evidence TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_evidence TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_evidence_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_evidence")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_evidence rows need revision 0320_platform_evidence; delete them before downgrading")
    op.drop_table("platform_evidence", schema="btbs")
