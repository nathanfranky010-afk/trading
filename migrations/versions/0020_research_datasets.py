"""Research datasets. Upstream tables are unchanged.

Revision ID: 0020_research_datasets
Revises: 0019_operational_incidents
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchDataset

revision = "0020_research_datasets"
down_revision = "0019_operational_incidents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchDataset.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_datasets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_datasets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_datasets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_datasets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research datasets need revision 0020; delete them before downgrading")
    op.drop_table("research_datasets", schema="btbs")
