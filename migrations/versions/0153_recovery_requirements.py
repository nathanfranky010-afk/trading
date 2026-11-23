"""Unknown recovery requirements. Objectives stay empty.

Revision ID: 0153_recovery_requirements
Revises: 0152_telemetry_resilience
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryRequirement

revision = "0153_recovery_requirements"
down_revision = "0152_telemetry_resilience"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryRequirement.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_requirements TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_requirements TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_requirements_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_requirements")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery requirements need revision 0153; delete them before downgrading")
    op.drop_table("recovery_requirements", schema="btbs")
