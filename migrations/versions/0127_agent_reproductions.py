"""Unevaluated agent reproduction. Code hashes of 0 stay unverifiable.

Revision ID: 0127_agent_reproductions
Revises: 0126_agent_permissions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentReproduction

revision = "0127_agent_reproductions"
down_revision = "0126_agent_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentReproduction.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_reproductions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_reproductions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_reproductions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_reproductions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent reproductions need revision 0127; delete them before downgrading")
    op.drop_table("agent_reproductions", schema="btbs")
