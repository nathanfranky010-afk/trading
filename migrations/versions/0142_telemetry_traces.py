"""Unverified workflow traces. No missing link is fabricated.

Revision ID: 0142_telemetry_traces
Revises: 0141_telemetry_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryTrace

revision = "0142_telemetry_traces"
down_revision = "0141_telemetry_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryTrace.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_traces TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_traces TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_traces_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_traces")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry traces need revision 0142; delete them before downgrading")
    op.drop_table("telemetry_traces", schema="btbs")
