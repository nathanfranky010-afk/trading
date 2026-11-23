"""Unauthorized correction. Quarantined issues stay quarantined.

Revision ID: 0209_data_corrections
Revises: 0208_data_reconciliations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataCorrection

revision = "0209_data_corrections"
down_revision = "0208_data_reconciliations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataCorrection.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_corrections TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_corrections TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_corrections_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_corrections")).scalar()
    if rows:
        raise RuntimeError(f"{rows} correction rows need revision 0209_data_corrections; delete them before downgrading")
    op.drop_table("data_corrections", schema="btbs")
