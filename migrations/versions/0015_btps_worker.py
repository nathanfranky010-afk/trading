"""Paper worker checkpoint and one attempt per signal.

Revision ID: 0015_btps_worker
Revises: 0014_btps_reservations
Create Date: 2026-11-22
"""

from alembic import op

from app.database.models.btps import PaperAttempt, PaperWorker

revision = "0015_btps_worker"
down_revision = "0014_btps_reservations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperWorker.__table__.create(bind, checkfirst=True)
    PaperAttempt.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    PaperAttempt.__table__.drop(bind, checkfirst=True)
    PaperWorker.__table__.drop(bind, checkfirst=True)
