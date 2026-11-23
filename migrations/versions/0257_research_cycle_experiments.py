"""Unrun research experiment. No job is started.

Revision ID: 0257_research_cycle_experiments
Revises: 0256_research_cycle_hypotheses
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleExperiment

revision = "0257_research_cycle_experiments"
down_revision = "0256_research_cycle_hypotheses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleExperiment.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_experiments TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_experiments TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_experiments_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_experiments")).scalar()
    if rows:
        raise RuntimeError(f"{rows} experiment rows need revision 0257_research_cycle_experiments; delete them before downgrading")
    op.drop_table("research_cycle_experiments", schema="btbs")
