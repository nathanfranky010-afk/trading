"""A hypothesized cause. The confirmed cause stays empty.

Revision ID: 0147_telemetry_causes
Revises: 0146_telemetry_anomalies
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryCause

revision = "0147_telemetry_causes"
down_revision = "0146_telemetry_anomalies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryCause.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_causes TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_causes TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_causes_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_causes")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry causes need revision 0147; delete them before downgrading")
    op.drop_table("telemetry_causes", schema="btbs")
