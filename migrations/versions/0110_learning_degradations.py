"""Unevaluated degradation. The safety reading stays the Mission 16 decision.

Revision ID: 0110_learning_degradations
Revises: 0109_learning_costs
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningDegradation

revision = "0110_learning_degradations"
down_revision = "0109_learning_costs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningDegradation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_degradations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_degradations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_degradations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_degradations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning degradations need revision 0110; delete them before downgrading")
    op.drop_table("learning_degradations", schema="btbs")
