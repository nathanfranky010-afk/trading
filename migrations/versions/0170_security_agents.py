"""Refused agent security. Untrusted text grants no tool.

Revision ID: 0170_security_agents
Revises: 0169_security_supply
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityAgent

revision = "0170_security_agents"
down_revision = "0169_security_supply"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityAgent.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_agents TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_agents TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_agents_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_agents")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security agent rows need revision 0170; delete them before downgrading")
    op.drop_table("security_agents", schema="btbs")
