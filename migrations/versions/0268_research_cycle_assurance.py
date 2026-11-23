"""Unauthorized lifecycle assurance. No lifecycle is certified.

Revision ID: 0268_research_cycle_assurance
Revises: 0267_research_cycle_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleAssurance

revision = "0268_research_cycle_assurance"
down_revision = "0267_research_cycle_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} lifecycle assurance rows need revision 0268; delete them before downgrading")
    op.drop_table("research_cycle_assurance", schema="btbs")
