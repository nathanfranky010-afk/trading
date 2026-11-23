"""Unevaluated worker reliability. No worker is started.

Revision ID: 0285_reliability_workers
Revises: 0284_reliability_ingestion
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityWorker

revision = "0285_reliability_workers"
down_revision = "0284_reliability_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityWorker.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_workers TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_workers TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_workers_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_workers")).scalar()
    if rows:
        raise RuntimeError(f"{rows} worker reliability rows need revision 0285_reliability_workers; delete them before downgrading")
    op.drop_table("reliability_workers", schema="btbs")
