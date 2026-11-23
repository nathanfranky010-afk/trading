"""Unevaluated portfolio learning. Virtual capital stays empty.

Revision ID: 0113_learning_portfolios
Revises: 0112_learning_safeguards
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LearningPortfolio

revision = "0113_learning_portfolios"
down_revision = "0112_learning_safeguards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LearningPortfolio.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.learning_portfolios TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.learning_portfolios TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.learning_portfolios_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.learning_portfolios")).scalar()
    if rows:
        raise RuntimeError(f"{rows} learning portfolios need revision 0113; delete them before downgrading")
    op.drop_table("learning_portfolios", schema="btbs")
