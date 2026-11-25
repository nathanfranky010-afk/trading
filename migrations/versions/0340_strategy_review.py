"""Signal review states and a human strategy review. The publisher still writes UNVALIDATED.

Revision ID: 0340_strategy_review
Revises: 0339_paper_replay
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btss import StrategyReview

revision = "0340_strategy_review"
down_revision = "0339_paper_replay"
branch_labels = None
depends_on = None

STATUSES = "('UNVALIDATED', 'VALIDATION_PENDING', 'VALIDATED', 'REJECTED', 'EXPIRED', 'REVOKED')"
NAME = "ck_strategy_signals_validation_known"


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_signals DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_signals ADD CONSTRAINT {NAME} CHECK (validation_status IN {STATUSES})"))
    StrategyReview.__table__.create(bind, checkfirst=True)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btss.strategy_reviews TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btss.strategy_reviews TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btss TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    other = bind.execute(
        sa.text(
            "SELECT count(*) FROM btss.strategy_signals "
            "WHERE validation_status NOT IN ('UNVALIDATED', 'VALIDATED')"
        )
    ).scalar()
    reviews = bind.execute(sa.text("SELECT count(*) FROM btss.strategy_reviews")).scalar()
    if other or reviews:
        raise RuntimeError("signal reviews need revision 0340_strategy_review; clear them before downgrading")
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_signals DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btss.strategy_signals ADD CONSTRAINT {NAME} "
            "CHECK (validation_status IN ('UNVALIDATED', 'VALIDATED'))"
        )
    )
    op.drop_table("strategy_reviews", schema="btss")
