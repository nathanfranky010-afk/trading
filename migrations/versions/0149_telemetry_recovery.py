"""Unauthorized recovery. The recommendation does not repair the archive.

Revision ID: 0149_telemetry_recovery
Revises: 0148_telemetry_impacts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryRecovery

revision = "0149_telemetry_recovery"
down_revision = "0148_telemetry_impacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryRecovery.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_recovery TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_recovery TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_recovery_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_recovery")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry recovery rows need revision 0149; delete them before downgrading")
    op.drop_table("telemetry_recovery", schema="btbs")
