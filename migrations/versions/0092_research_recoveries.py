"""An unevaluated research recovery. No fault is injected.

Revision ID: 0092_research_recoveries
Revises: 0091_research_promotions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchRecovery

revision = "0092_research_recoveries"
down_revision = "0091_research_promotions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchRecovery.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_recoveries TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_recoveries TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_recoveries_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_recoveries")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research recoveries need revision 0092; delete them before downgrading")
    op.drop_table("research_recoveries", schema="btbs")
