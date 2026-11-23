"""Unevaluated platform research. Stored runs are not acceptance.

Revision ID: 0313_platform_research
Revises: 0312_platform_data
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformResearch

revision = "0313_platform_research"
down_revision = "0312_platform_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformResearch.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_research TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_research TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_research_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_research")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_research rows need revision 0313_platform_research; delete them before downgrading")
    op.drop_table("platform_research", schema="btbs")
