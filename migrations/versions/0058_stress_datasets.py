"""A rejected stress dataset. Missing returns are not filled.

Revision ID: 0058_stress_datasets
Revises: 0057_portfolio_policy_requests
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressDataset

revision = "0058_stress_datasets"
down_revision = "0057_portfolio_policy_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressDataset.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_datasets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_datasets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_datasets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_datasets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress datasets need revision 0058; delete them before downgrading")
    op.drop_table("stress_datasets", schema="btbs")
