"""Unrun corruption test. A clear scan is not a corruption test.

Revision ID: 0214_data_corruptions
Revises: 0213_data_invalidations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataCorruption

revision = "0214_data_corruptions"
down_revision = "0213_data_invalidations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataCorruption.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_corruptions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_corruptions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_corruptions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_corruptions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} corruption rows need revision 0214; delete them before downgrading")
    op.drop_table("data_corruptions", schema="btbs")
