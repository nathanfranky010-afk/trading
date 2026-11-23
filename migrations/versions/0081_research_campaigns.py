"""An unauthorized research campaign. No budget is stored.

Revision ID: 0081_research_campaigns
Revises: 0080_regime_certifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCampaign

revision = "0081_research_campaigns"
down_revision = "0080_regime_certifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCampaign.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_campaigns TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_campaigns TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_campaigns_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_campaigns")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research campaigns need revision 0081; delete them before downgrading")
    op.drop_table("research_campaigns", schema="btbs")
