"""Failed platform data reading. The measured hole stays visible.

Revision ID: 0312_platform_data
Revises: 0311_platform_candidate
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformData

revision = "0312_platform_data"
down_revision = "0311_platform_candidate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformData.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_data TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_data TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_data_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_data")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_data rows need revision 0312_platform_data; delete them before downgrading")
    op.drop_table("platform_data", schema="btbs")
