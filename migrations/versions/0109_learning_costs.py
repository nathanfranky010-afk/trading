"""Uncalibrated cost and liquidity learning. A stored zero is not learned price impact.

Revision ID: 0109_learning_costs
Revises: 0108_learning_calibrations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningCost

revision = "0109_learning_costs"
down_revision = "0108_learning_calibrations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningCost.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_costs TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_costs TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_costs_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_costs")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning costs need revision 0109; delete them before downgrading")
    op.drop_table("learning_costs", schema="btbs")
