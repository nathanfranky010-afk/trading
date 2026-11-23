"""Unresolved impact. Paper accounts stay closed.

Revision ID: 0148_telemetry_impacts
Revises: 0147_telemetry_causes
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryImpact

revision = "0148_telemetry_impacts"
down_revision = "0147_telemetry_causes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryImpact.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_impacts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_impacts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_impacts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_impacts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry impacts need revision 0148; delete them before downgrading")
    op.drop_table("telemetry_impacts", schema="btbs")
