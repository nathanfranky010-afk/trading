"""Unevaluated temporal integrity. Availability stays unused.

Revision ID: 0207_data_temporal_checks
Revises: 0206_data_subnet_checks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataTemporalCheck

revision = "0207_data_temporal_checks"
down_revision = "0206_data_subnet_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataTemporalCheck.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_temporal_checks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_temporal_checks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_temporal_checks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_temporal_checks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} temporal integrity rows need revision 0207_data_temporal_checks; delete them before downgrading")
    op.drop_table("data_temporal_checks", schema="btbs")
