"""Operational status rows. Upstream tables are unchanged.

Revision ID: 0018_operational_status
Revises: 0017_btes_schema
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.schema import OperationalStatus

revision = "0018_operational_status"
down_revision = "0017_btes_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    OperationalStatus.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btis.operational_status TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btis.operational_status TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btis.operational_status_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btis.operational_status")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operational status rows need revision 0018; delete them before downgrading")
    op.drop_table("operational_status")
