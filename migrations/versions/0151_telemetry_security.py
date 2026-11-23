"""Refused observability security. A clear scan does not grant a tool.

Revision ID: 0151_telemetry_security
Revises: 0150_telemetry_slos
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetrySecurity

revision = "0151_telemetry_security"
down_revision = "0150_telemetry_slos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetrySecurity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_security TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_security TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_security_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_security")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry security rows need revision 0151; delete them before downgrading")
    op.drop_table("telemetry_security", schema="btbs")
