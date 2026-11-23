"""Unevaluated lineage. No fingerprint is stored.

Revision ID: 0210_data_lineage
Revises: 0209_data_corrections
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataLineage

revision = "0210_data_lineage"
down_revision = "0209_data_corrections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataLineage.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_lineage TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_lineage TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_lineage_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_lineage")).scalar()
    if rows:
        raise RuntimeError(f"{rows} lineage rows need revision 0210_data_lineage; delete them before downgrading")
    op.drop_table("data_lineage", schema="btbs")
