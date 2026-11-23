"""Operational incidents. Upstream tables are unchanged.

Revision ID: 0019_operational_incidents
Revises: 0018_operational_status
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.schema import OperationalIncident

revision = "0019_operational_incidents"
down_revision = "0018_operational_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    OperationalIncident.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btis.operational_incidents TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btis.operational_incidents TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btis.operational_incidents_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btis.operational_incidents")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operational incidents need revision 0019; delete them before downgrading")
    op.drop_table("operational_incidents")
