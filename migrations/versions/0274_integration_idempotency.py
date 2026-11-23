"""Unevaluated idempotency reading. An empty ledger is not a proof.

Revision ID: 0274_integration_idempotency
Revises: 0273_integration_replays
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationIdempotency

revision = "0274_integration_idempotency"
down_revision = "0273_integration_replays"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationIdempotency.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_idempotency TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_idempotency TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_idempotency_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_idempotency")).scalar()
    if rows:
        raise RuntimeError(f"{rows} idempotency rows need revision 0274_integration_idempotency; delete them before downgrading")
    op.drop_table("integration_idempotency", schema="btbs")
