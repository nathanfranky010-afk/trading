"""Unevaluated recovery reading. No restore is run.

Revision ID: 0275_integration_recovery
Revises: 0274_integration_idempotency
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationRecovery

revision = "0275_integration_recovery"
down_revision = "0274_integration_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationRecovery.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_recovery TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_recovery TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_recovery_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_recovery")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery rows need revision 0275_integration_recovery; delete them before downgrading")
    op.drop_table("integration_recovery", schema="btbs")
