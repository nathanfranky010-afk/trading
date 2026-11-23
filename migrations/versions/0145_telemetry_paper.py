"""Unevaluated paper observability. An empty ledger is not execution quality.

Revision ID: 0145_telemetry_paper
Revises: 0144_telemetry_research
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryPaper

revision = "0145_telemetry_paper"
down_revision = "0144_telemetry_research"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryPaper.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_paper TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_paper TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_paper_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_paper")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry paper rows need revision 0145; delete them before downgrading")
    op.drop_table("telemetry_paper", schema="btbs")
