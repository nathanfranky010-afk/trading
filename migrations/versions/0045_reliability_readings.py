"""Stored reliability measurements. Unmeasured latency stays unmeasured.

Revision ID: 0045_reliability_readings
Revises: 0044_operational_rollbacks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityReading

revision = "0045_reliability_readings"
down_revision = "0044_operational_rollbacks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityReading.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_readings TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_readings TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_readings_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_readings")).scalar()
    if rows:
        raise RuntimeError(f"{rows} reliability readings need revision 0045; delete them before downgrading")
    op.drop_table("reliability_readings", schema="btbs")
