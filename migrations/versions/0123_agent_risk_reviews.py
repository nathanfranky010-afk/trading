"""An unevaluated risk review. No APPROVE decision is written.

Revision ID: 0123_agent_risk_reviews
Revises: 0122_agent_adversarial
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentRiskReview

revision = "0123_agent_risk_reviews"
down_revision = "0122_agent_adversarial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentRiskReview.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_risk_reviews TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_risk_reviews TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_risk_reviews_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_risk_reviews")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent risk reviews need revision 0123; delete them before downgrading")
    op.drop_table("agent_risk_reviews", schema="btbs")
