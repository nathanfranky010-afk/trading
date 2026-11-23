"""Unknown operations reading. Missing telemetry is not healthy.

Revision ID: 0278_integration_operations
Revises: 0277_integration_invalidation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationObservability

revision = "0278_integration_operations"
down_revision = "0277_integration_invalidation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationObservability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_observability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_observability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_observability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_observability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operations rows need revision 0278_integration_operations; delete them before downgrading")
    op.drop_table("integration_observability", schema="btbs")
