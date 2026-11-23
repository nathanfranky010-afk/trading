"""Failed platform risk reading. The account path stays open.

Revision ID: 0314_platform_risk
Revises: 0313_platform_research
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformRisk

revision = "0314_platform_risk"
down_revision = "0313_platform_research"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformRisk.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_risk TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_risk TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_risk_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_risk")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_risk rows need revision 0314_platform_risk; delete them before downgrading")
    op.drop_table("platform_risk", schema="btbs")
