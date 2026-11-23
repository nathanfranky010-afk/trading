"""Uncontracted agent roles. No tool is granted.

Revision ID: 0117_agent_contracts
Revises: 0116_learning_governance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentContract

revision = "0117_agent_contracts"
down_revision = "0116_learning_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent contracts need revision 0117; delete them before downgrading")
    op.drop_table("agent_contracts", schema="btbs")
