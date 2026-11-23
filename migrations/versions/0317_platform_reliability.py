"""Unevaluated platform reliability. Recovery objectives stay empty.

Revision ID: 0317_platform_reliability
Revises: 0316_platform_integration
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformReliability

revision = "0317_platform_reliability"
down_revision = "0316_platform_integration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformReliability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_reliability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_reliability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_reliability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_reliability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_reliability rows need revision 0317_platform_reliability; delete them before downgrading")
    op.drop_table("platform_reliability", schema="btbs")
