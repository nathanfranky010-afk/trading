"""Failed execution revalidation. A stored zero is not robustness.

Revision ID: 0260_research_cycle_execution
Revises: 0259_research_cycle_statistics
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleExecution

revision = "0260_research_cycle_execution"
down_revision = "0259_research_cycle_statistics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleExecution.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_execution TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_execution TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_execution_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_execution")).scalar()
    if rows:
        raise RuntimeError(f"{rows} execution rows need revision 0260_research_cycle_execution; delete them before downgrading")
    op.drop_table("research_cycle_execution", schema="btbs")
