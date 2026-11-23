"""Unauthorized release reliability. No unit is installed.

Revision ID: 0292_reliability_releases
Revises: 0291_reliability_runbooks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityRelease

revision = "0292_reliability_releases"
down_revision = "0291_reliability_runbooks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityRelease.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_releases TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_releases TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_releases_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_releases")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release reliability rows need revision 0292_reliability_releases; delete them before downgrading")
    op.drop_table("reliability_releases", schema="btbs")
