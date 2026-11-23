"""Unrun endurance. No soak is started.

Revision ID: 0288_reliability_endurance
Revises: 0287_reliability_capacity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityEndurance

revision = "0288_reliability_endurance"
down_revision = "0287_reliability_capacity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityEndurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_endurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_endurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_endurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_endurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} endurance rows need revision 0288_reliability_endurance; delete them before downgrading")
    op.drop_table("reliability_endurance", schema="btbs")
