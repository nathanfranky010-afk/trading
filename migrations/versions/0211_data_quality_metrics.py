"""Failed quality metrics. No score is stored.

Revision ID: 0211_data_quality_metrics
Revises: 0210_data_lineage
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataQualityMetric

revision = "0211_data_quality_metrics"
down_revision = "0210_data_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataQualityMetric.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_quality_metrics TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_quality_metrics TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_quality_metrics_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_quality_metrics")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality metric rows need revision 0211_data_quality_metrics; delete them before downgrading")
    op.drop_table("data_quality_metrics", schema="btbs")
