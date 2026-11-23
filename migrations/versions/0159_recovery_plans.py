"""Unauthorized recovery orchestration. No stage is executed.

Revision ID: 0159_recovery_plans
Revises: 0158_recovery_governance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryPlan

revision = "0159_recovery_plans"
down_revision = "0158_recovery_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryPlan.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_plans TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_plans TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_plans_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_plans")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery plans need revision 0159; delete them before downgrading")
    op.drop_table("recovery_plans", schema="btbs")
