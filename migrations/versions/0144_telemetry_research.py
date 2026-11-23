"""Unevaluated research observability. Empty tables stay unknown.

Revision ID: 0144_telemetry_research
Revises: 0143_telemetry_chain
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryResearch

revision = "0144_telemetry_research"
down_revision = "0143_telemetry_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryResearch.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_research TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_research TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_research_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_research")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry research rows need revision 0144; delete them before downgrading")
    op.drop_table("telemetry_research", schema="btbs")
