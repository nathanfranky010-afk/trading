"""Unverified agent provenance. No observation is fabricated.

Revision ID: 0119_agent_provenance
Revises: 0118_agent_coordinators
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentProvenance

revision = "0119_agent_provenance"
down_revision = "0118_agent_coordinators"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentProvenance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_provenance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_provenance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_provenance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_provenance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent provenance rows need revision 0119; delete them before downgrading")
    op.drop_table("agent_provenance", schema="btbs")
