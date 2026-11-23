"""Unrun agent-safety test. A clear scan is not an agent safety test.

Revision ID: 0267_research_cycle_stress
Revises: 0266_cycle_certification
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleStress

revision = "0267_research_cycle_stress"
down_revision = "0266_cycle_certification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent safety rows need revision 0267; delete them before downgrading")
    op.drop_table("research_cycle_stress", schema="btbs")
