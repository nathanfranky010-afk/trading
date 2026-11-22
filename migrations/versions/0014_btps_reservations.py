"""Open paper reservations for unfilled risk approvals.

Revision ID: 0014_btps_reservations
Revises: 0013_btps_accounts
Create Date: 2026-11-22
"""

from alembic import op

from app.database.models.btps import PaperReservation

revision = "0014_btps_reservations"
down_revision = "0013_btps_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    PaperReservation.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    PaperReservation.__table__.drop(op.get_bind(), checkfirst=True)
