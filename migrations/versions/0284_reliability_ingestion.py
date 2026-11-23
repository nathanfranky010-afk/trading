"""Failed ingestion reliability. The hole stays visible.

Revision ID: 0284_reliability_ingestion
Revises: 0283_reliability_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityIngestion

revision = "0284_reliability_ingestion"
down_revision = "0283_reliability_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityIngestion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_ingestion TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_ingestion TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_ingestion_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_ingestion")).scalar()
    if rows:
        raise RuntimeError(f"{rows} ingestion reliability rows need revision 0284_reliability_ingestion; delete them before downgrading")
    op.drop_table("reliability_ingestion", schema="btbs")
