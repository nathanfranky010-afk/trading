"""Unauthorized retirement. No strategy is suspended.

Revision ID: 0265_research_cycle_retirements
Revises: 0264_research_cycle_observations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleRetirement

revision = "0265_research_cycle_retirements"
down_revision = "0264_research_cycle_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleRetirement.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_retirements TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_retirements TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_retirements_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_retirements")).scalar()
    if rows:
        raise RuntimeError(f"{rows} retirement rows need revision 0265_research_cycle_retirements; delete them before downgrading")
    op.drop_table("research_cycle_retirements", schema="btbs")
