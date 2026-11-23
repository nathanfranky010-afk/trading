"""Unevaluated agent validation. The holdout stays unsearched.

Revision ID: 0121_agent_validations
Revises: 0120_agent_research
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentValidation

revision = "0121_agent_validations"
down_revision = "0120_agent_research"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentValidation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_validations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_validations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_validations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_validations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent validations need revision 0121; delete them before downgrading")
    op.drop_table("agent_validations", schema="btbs")
