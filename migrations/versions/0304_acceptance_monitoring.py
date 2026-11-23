"""Unknown monitoring reading. Missing telemetry is not healthy.

Revision ID: 0304_acceptance_monitoring
Revises: 0303_acceptance_boundary
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceMonitoring

revision = "0304_acceptance_monitoring"
down_revision = "0303_acceptance_boundary"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceMonitoring.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_monitoring TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_monitoring TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_monitoring_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_monitoring")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring rows need revision 0304_acceptance_monitoring; delete them before downgrading")
    op.drop_table("acceptance_monitoring", schema="btbs")
