"""An unscored portfolio validation. The holdout is not searched.

Revision ID: 0055_portfolio_validations
Revises: 0054_portfolio_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioValidation

revision = "0055_portfolio_validations"
down_revision = "0054_portfolio_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioValidation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_validations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_validations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_validations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_validations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio validations need revision 0055; delete them before downgrading")
    op.drop_table("portfolio_validations", schema="btbs")
