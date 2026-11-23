"""Unknown incident reading. Missing telemetry is not healthy.

Revision ID: 0290_reliability_incidents
Revises: 0289_reliability_recovery
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityIncident

revision = "0290_reliability_incidents"
down_revision = "0289_reliability_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityIncident.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_incidents TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_incidents TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_incidents_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_incidents")).scalar()
    if rows:
        raise RuntimeError(f"{rows} incident rows need revision 0290_reliability_incidents; delete them before downgrading")
    op.drop_table("reliability_incidents", schema="btbs")
