"""An unauthorized agent decision. A recommendation grants nothing.

Revision ID: 0125_agent_decisions
Revises: 0124_agent_aggregations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentDecision

revision = "0125_agent_decisions"
down_revision = "0124_agent_aggregations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentDecision.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_decisions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_decisions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_decisions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_decisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent decisions need revision 0125; delete them before downgrading")
    op.drop_table("agent_decisions", schema="btbs")
