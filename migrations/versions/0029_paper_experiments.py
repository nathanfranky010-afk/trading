"""Paper experiments. A refused review opens no account.

Revision ID: 0029_paper_experiments
Revises: 0028_rebalance_decisions
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperExperiment

revision = "0029_paper_experiments"
down_revision = "0028_rebalance_decisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperExperiment.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_experiments TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_experiments TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_experiments_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_experiments")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper experiments need revision 0029; delete them before downgrading")
    op.drop_table("paper_experiments", schema="btbs")
