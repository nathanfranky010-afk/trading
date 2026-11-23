"""An unattributed learning reading. The journal stores no component.

Revision ID: 0106_learning_attributions
Revises: 0105_learning_outcomes
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningAttribution

revision = "0106_learning_attributions"
down_revision = "0105_learning_outcomes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningAttribution.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_attributions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_attributions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_attributions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_attributions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning attributions need revision 0106; delete them before downgrading")
    op.drop_table("learning_attributions", schema="btbs")
