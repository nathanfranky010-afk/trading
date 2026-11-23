"""An unregistered hypothesis reading. The four templates are not bound.

Revision ID: 0082_research_hypotheses
Revises: 0081_research_campaigns
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchHypothesisRegistry

revision = "0082_research_hypotheses"
down_revision = "0081_research_campaigns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchHypothesisRegistry.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_hypothesis_registries TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_hypothesis_registries TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_hypothesis_registries_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_hypothesis_registries")).scalar()
    if rows:
        raise RuntimeError(f"{rows} hypothesis registries need revision 0082; delete them before downgrading")
    op.drop_table("research_hypothesis_registries", schema="btbs")
