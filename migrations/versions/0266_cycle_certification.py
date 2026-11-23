"""Unauthorized lifecycle certification. No lifecycle is certified.

Revision ID: 0266_cycle_certification
Revises: 0265_research_cycle_retirements
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleCertification

revision = "0266_cycle_certification"
down_revision = "0265_research_cycle_retirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} lifecycle certification rows need revision 0266; delete them before downgrading")
    op.drop_table("research_cycle_certifications", schema="btbs")
