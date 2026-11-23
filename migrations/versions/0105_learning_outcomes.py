"""An unreconciled paper outcome. Empty times are not a fill.

Revision ID: 0105_learning_outcomes
Revises: 0104_paper_release_securities
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningOutcome

revision = "0105_learning_outcomes"
down_revision = "0104_paper_release_securities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningOutcome.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_outcomes TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_outcomes TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_outcomes_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_outcomes")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning outcomes need revision 0105; delete them before downgrading")
    op.drop_table("learning_outcomes", schema="btbs")
