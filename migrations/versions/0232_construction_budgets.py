"""Infeasible capital budget. No weight is written.

Revision ID: 0232_construction_budgets
Revises: 0231_construction_dependencies
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionBudget

revision = "0232_construction_budgets"
down_revision = "0231_construction_dependencies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionBudget.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_budgets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_budgets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_budgets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_budgets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} budget rows need revision 0232_construction_budgets; delete them before downgrading")
    op.drop_table("construction_budgets", schema="btbs")
