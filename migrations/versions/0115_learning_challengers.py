"""An uncompared champion–challenger reading. No champion is replaced.

Revision ID: 0115_learning_challengers
Revises: 0114_learning_lifecycles
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningChallenger

revision = "0115_learning_challengers"
down_revision = "0114_learning_lifecycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningChallenger.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_challengers TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_challengers TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_challengers_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_challengers")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning challengers need revision 0115; delete them before downgrading")
    op.drop_table("learning_challengers", schema="btbs")
