"""Insufficient hypothesis evidence. No hypothesis is invented.

Revision ID: 0256_research_cycle_hypotheses
Revises: 0255_research_cycle_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleHypothesis

revision = "0256_research_cycle_hypotheses"
down_revision = "0255_research_cycle_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleHypothesis.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_hypotheses TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_hypotheses TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_hypotheses_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_hypotheses")).scalar()
    if rows:
        raise RuntimeError(f"{rows} hypothesis rows need revision 0256_research_cycle_hypotheses; delete them before downgrading")
    op.drop_table("research_cycle_hypotheses", schema="btbs")
