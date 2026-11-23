"""An unopened paper portfolio. No account is created.

Revision ID: 0056_portfolio_experiments
Revises: 0055_portfolio_validations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioExperiment

revision = "0056_portfolio_experiments"
down_revision = "0055_portfolio_validations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioExperiment.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_experiments TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_experiments TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_experiments_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_experiments")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio experiments need revision 0056; delete them before downgrading")
    op.drop_table("portfolio_experiments", schema="btbs")
