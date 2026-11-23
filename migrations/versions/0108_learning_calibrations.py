"""Unevaluated forecast calibration. A score is not a probability.

Revision ID: 0108_learning_calibrations
Revises: 0107_learning_gaps
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningCalibration

revision = "0108_learning_calibrations"
down_revision = "0107_learning_gaps"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningCalibration.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_calibrations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_calibrations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_calibrations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_calibrations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning calibrations need revision 0108; delete them before downgrading")
    op.drop_table("learning_calibrations", schema="btbs")
