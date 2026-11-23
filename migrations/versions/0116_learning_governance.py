"""Failed learning governance. Learning does not authorize a release.

Revision ID: 0116_learning_governance
Revises: 0115_learning_challengers
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningGovernance

revision = "0116_learning_governance"
down_revision = "0115_learning_challengers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningGovernance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_governance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_governance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_governance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_governance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning governance rows need revision 0116; delete them before downgrading")
    op.drop_table("learning_governance", schema="btbs")
