"""Refused platform governance. No agent contract is stored.

Revision ID: 0315_platform_governance
Revises: 0314_platform_risk
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformGovernance

revision = "0315_platform_governance"
down_revision = "0314_platform_risk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformGovernance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_governance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_governance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_governance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_governance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_governance rows need revision 0315_platform_governance; delete them before downgrading")
    op.drop_table("platform_governance", schema="btbs")
