"""Unevaluated resilience. No fault is injected.

Revision ID: 0152_telemetry_resilience
Revises: 0151_telemetry_security
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryResilience

revision = "0152_telemetry_resilience"
down_revision = "0151_telemetry_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryResilience.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_resilience TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_resilience TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_resilience_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_resilience")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry resilience rows need revision 0152; delete them before downgrading")
    op.drop_table("telemetry_resilience", schema="btbs")
