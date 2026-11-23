"""Refused agent reading. No tool is granted.

Revision ID: 0298_acceptance_agents
Revises: 0297_acceptance_identity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceAgent

revision = "0298_acceptance_agents"
down_revision = "0297_acceptance_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceAgent.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_agents TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_agents TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_agents_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_agents")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent security rows need revision 0298_acceptance_agents; delete them before downgrading")
    op.drop_table("acceptance_agents", schema="btbs")
