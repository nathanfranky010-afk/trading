"""Unauthorized research feedback. The templates stay unbound.

Revision ID: 0111_learning_feedback
Revises: 0110_learning_degradations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningFeedback

revision = "0111_learning_feedback"
down_revision = "0110_learning_degradations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningFeedback.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_feedback TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_feedback TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_feedback_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_feedback")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning feedback rows need revision 0111; delete them before downgrading")
    op.drop_table("learning_feedback", schema="btbs")
