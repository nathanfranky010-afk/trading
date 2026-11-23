"""Unevaluated recovery objectives. No restore is run.

Revision ID: 0289_reliability_recovery
Revises: 0288_reliability_endurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityRecovery

revision = "0289_reliability_recovery"
down_revision = "0288_reliability_endurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityRecovery.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_recovery TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_recovery TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_recovery_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_recovery")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery objective rows need revision 0289_reliability_recovery; delete them before downgrading")
    op.drop_table("reliability_recovery", schema="btbs")
