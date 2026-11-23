"""Unevaluated recovery verification. Material failures block certification.

Revision ID: 0160_recovery_verifications
Revises: 0159_recovery_plans
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryVerification

revision = "0160_recovery_verifications"
down_revision = "0159_recovery_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryVerification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_verifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_verifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_verifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_verifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery verifications need revision 0160; delete them before downgrading")
    op.drop_table("recovery_verifications", schema="btbs")
