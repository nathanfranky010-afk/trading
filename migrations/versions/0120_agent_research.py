"""An unauthorized research agent. The templates stay unbound.

Revision ID: 0120_agent_research
Revises: 0119_agent_provenance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentResearch

revision = "0120_agent_research"
down_revision = "0119_agent_provenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentResearch.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_research TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_research TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_research_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_research")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent research rows need revision 0120; delete them before downgrading")
    op.drop_table("agent_research", schema="btbs")
