"""Refused agent permissions. Limits stay empty.

Revision ID: 0126_agent_permissions
Revises: 0125_agent_decisions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentPermission

revision = "0126_agent_permissions"
down_revision = "0125_agent_decisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentPermission.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_permissions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_permissions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_permissions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_permissions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent permissions need revision 0126; delete them before downgrading")
    op.drop_table("agent_permissions", schema="btbs")
