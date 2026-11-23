"""Insufficient ledger reading. No balance is invented.

Revision ID: 0272_integration_ledgers
Revises: 0271_integration_consistency
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationLedger

revision = "0272_integration_ledgers"
down_revision = "0271_integration_consistency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationLedger.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_ledgers TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_ledgers TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_ledgers_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_ledgers")).scalar()
    if rows:
        raise RuntimeError(f"{rows} ledger rows need revision 0272_integration_ledgers; delete them before downgrading")
    op.drop_table("integration_ledgers", schema="btbs")
