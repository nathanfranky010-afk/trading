"""Unresolved agent aggregation. Agreement is not proof.

Revision ID: 0124_agent_aggregations
Revises: 0123_agent_risk_reviews
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentAggregation

revision = "0124_agent_aggregations"
down_revision = "0123_agent_risk_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentAggregation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_aggregations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_aggregations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_aggregations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_aggregations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent aggregations need revision 0124; delete them before downgrading")
    op.drop_table("agent_aggregations", schema="btbs")
