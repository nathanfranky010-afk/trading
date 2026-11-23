"""Unevaluated storage. No index or setting was changed.

Revision ID: 0179_performance_storage
Revises: 0178_performance_profiles
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceStorage

revision = "0179_performance_storage"
down_revision = "0178_performance_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceStorage.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_storage TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_storage TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_storage_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_storage")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance storage rows need revision 0179; delete them before downgrading")
    op.drop_table("performance_storage", schema="btbs")
