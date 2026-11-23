"""Unevaluated agent reliability. Job 109 stays paused.

Revision ID: 0128_agent_reliability
Revises: 0127_agent_reproductions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentReliability

revision = "0128_agent_reliability"
down_revision = "0127_agent_reproductions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentReliability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_reliability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_reliability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_reliability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_reliability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent reliability rows need revision 0128; delete them before downgrading")
    op.drop_table("agent_reliability", schema="btbs")
