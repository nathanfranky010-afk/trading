"""Unauthorized governance reading. No agent approves itself.

Revision ID: 0276_integration_governance
Revises: 0275_integration_recovery
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationGovernance

revision = "0276_integration_governance"
down_revision = "0275_integration_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationGovernance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_governance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_governance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_governance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_governance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} governance rows need revision 0276_integration_governance; delete them before downgrading")
    op.drop_table("integration_governance", schema="btbs")
