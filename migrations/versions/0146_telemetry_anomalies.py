"""An observed anomaly. No containment is run.

Revision ID: 0146_telemetry_anomalies
Revises: 0145_telemetry_paper
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryAnomaly

revision = "0146_telemetry_anomalies"
down_revision = "0145_telemetry_paper"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryAnomaly.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_anomalies TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_anomalies TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_anomalies_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_anomalies")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry anomalies need revision 0146; delete them before downgrading")
    op.drop_table("telemetry_anomalies", schema="btbs")
