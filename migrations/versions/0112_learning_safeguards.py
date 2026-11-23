"""A sealed learning safeguard. The gapped window is not an untouched holdout.

Revision ID: 0112_learning_safeguards
Revises: 0111_learning_feedback
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningSafeguard

revision = "0112_learning_safeguards"
down_revision = "0111_learning_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningSafeguard.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_safeguards TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_safeguards TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_safeguards_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_safeguards")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning safeguards need revision 0112; delete them before downgrading")
    op.drop_table("learning_safeguards", schema="btbs")
