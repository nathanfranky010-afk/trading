"""An unrecommended learning lifecycle. The seven names are not written.

Revision ID: 0114_learning_lifecycles
Revises: 0113_learning_portfolios
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningLifecycle

revision = "0114_learning_lifecycles"
down_revision = "0113_learning_portfolios"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningLifecycle.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_lifecycles TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_lifecycles TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_lifecycles_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_lifecycles")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning lifecycles need revision 0114; delete them before downgrading")
    op.drop_table("learning_lifecycles", schema="btbs")
