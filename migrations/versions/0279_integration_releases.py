"""Unauthorized release reading. Nothing is deployed.

Revision ID: 0279_integration_releases
Revises: 0278_integration_operations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationRelease

revision = "0279_integration_releases"
down_revision = "0278_integration_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationRelease.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_releases TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_releases TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_releases_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_releases")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release rows need revision 0279_integration_releases; delete them before downgrading")
    op.drop_table("integration_releases", schema="btbs")
