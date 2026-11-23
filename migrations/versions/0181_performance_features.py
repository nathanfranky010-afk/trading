"""Unevaluated feature performance. The analytics pass is not run.

Revision ID: 0181_performance_features
Revises: 0180_performance_ingestion
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceFeature

revision = "0181_performance_features"
down_revision = "0180_performance_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceFeature.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_features TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_features TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_features_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_features")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance feature rows need revision 0181; delete them before downgrading")
    op.drop_table("performance_features", schema="btbs")
