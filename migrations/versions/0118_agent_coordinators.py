"""An unscheduled agent coordinator. No privilege is escalated.

Revision ID: 0118_agent_coordinators
Revises: 0117_agent_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentCoordinator

revision = "0118_agent_coordinators"
down_revision = "0117_agent_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentCoordinator.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_coordinators TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_coordinators TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_coordinators_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_coordinators")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent coordinators need revision 0118; delete them before downgrading")
    op.drop_table("agent_coordinators", schema="btbs")
