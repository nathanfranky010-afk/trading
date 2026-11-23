"""Unauthorized invalidation. No historical row is rewritten.

Revision ID: 0213_data_invalidations
Revises: 0212_data_certifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataInvalidation

revision = "0213_data_invalidations"
down_revision = "0212_data_certifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataInvalidation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_invalidations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_invalidations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_invalidations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_invalidations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} invalidation rows need revision 0213_data_invalidations; delete them before downgrading")
    op.drop_table("data_invalidations", schema="btbs")
