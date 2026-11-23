"""Unevaluated paper observation. The journal stays empty.

Revision ID: 0264_research_cycle_observations
Revises: 0263_research_cycle_promotions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleObservation

revision = "0264_research_cycle_observations"
down_revision = "0263_research_cycle_promotions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleObservation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_observations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_observations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_observations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_observations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} observation rows need revision 0264_research_cycle_observations; delete them before downgrading")
    op.drop_table("research_cycle_observations", schema="btbs")
