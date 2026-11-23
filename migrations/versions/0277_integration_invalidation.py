"""Unauthorized invalidation. No certificate row is deleted.

Revision ID: 0277_integration_invalidation
Revises: 0276_integration_governance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationInvalidation

revision = "0277_integration_invalidation"
down_revision = "0276_integration_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationInvalidation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_invalidations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_invalidations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_invalidations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_invalidations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} invalidation rows need revision 0277_integration_invalidation; delete them before downgrading")
    op.drop_table("integration_invalidations", schema="btbs")
