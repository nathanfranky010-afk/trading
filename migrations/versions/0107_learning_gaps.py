"""An uncompared research-to-paper gap. Run 82 is not a paper observation.

Revision ID: 0107_learning_gaps
Revises: 0106_learning_attributions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningGap

revision = "0107_learning_gaps"
down_revision = "0106_learning_attributions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningGap.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_gaps TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_gaps TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_gaps_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_gaps")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning gaps need revision 0107; delete them before downgrading")
    op.drop_table("learning_gaps", schema="btbs")
