"""Unevaluated identity reading. No name is stored.

Revision ID: 0297_acceptance_identity
Revises: 0296_acceptance_threats
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceIdentity

revision = "0297_acceptance_identity"
down_revision = "0296_acceptance_threats"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceIdentity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_identities TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_identities TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_identities_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_identities")).scalar()
    if rows:
        raise RuntimeError(f"{rows} identity rows need revision 0297_acceptance_identity; delete them before downgrading")
    op.drop_table("acceptance_identities", schema="btbs")
