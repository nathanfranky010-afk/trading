"""Unrun platform integration. No replay was executed.

Revision ID: 0316_platform_integration
Revises: 0315_platform_governance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformIntegration

revision = "0316_platform_integration"
down_revision = "0315_platform_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformIntegration.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_integration TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_integration TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_integration_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_integration")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_integration rows need revision 0316_platform_integration; delete them before downgrading")
    op.drop_table("platform_integration", schema="btbs")
