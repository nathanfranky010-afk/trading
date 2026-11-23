"""Failed ingestion capacity. Throughput stays empty.

Revision ID: 0180_performance_ingestion
Revises: 0179_performance_storage
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceIngestion

revision = "0180_performance_ingestion"
down_revision = "0179_performance_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceIngestion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_ingestion TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_ingestion TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_ingestion_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_ingestion")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance ingestion rows need revision 0180; delete them before downgrading")
    op.drop_table("performance_ingestion", schema="btbs")
