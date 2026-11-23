"""Unevaluated service objectives. New objectives and error budgets stay empty.

Revision ID: 0150_telemetry_slos
Revises: 0149_telemetry_recovery
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetrySlo

revision = "0150_telemetry_slos"
down_revision = "0149_telemetry_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetrySlo.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_slos TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_slos TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_slos_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_slos")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry service objectives need revision 0150; delete them before downgrading")
    op.drop_table("telemetry_slos", schema="btbs")
