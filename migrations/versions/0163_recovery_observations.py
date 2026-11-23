"""Unknown recovery observability. Missing telemetry is not success.

Revision ID: 0163_recovery_observations
Revises: 0162_recovery_continuity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryObservation

revision = "0163_recovery_observations"
down_revision = "0162_recovery_continuity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryObservation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_observations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_observations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_observations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_observations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery observations need revision 0163; delete them before downgrading")
    op.drop_table("recovery_observations", schema="btbs")
