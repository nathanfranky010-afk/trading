"""Paper orders, fills, portfolio snapshots, and alerts.

Revision ID: 0016_btps_orders
Revises: 0015_btps_worker
Create Date: 2026-11-22
"""

from alembic import op

from app.database.models.btps import PaperAlert, PaperFill, PaperOrder, PaperSnapshot

revision = "0016_btps_orders"
down_revision = "0015_btps_worker"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperOrder.__table__.create(bind, checkfirst=True)
    PaperFill.__table__.create(bind, checkfirst=True)
    PaperSnapshot.__table__.create(bind, checkfirst=True)
    PaperAlert.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    PaperAlert.__table__.drop(bind, checkfirst=True)
    PaperSnapshot.__table__.drop(bind, checkfirst=True)
    PaperFill.__table__.drop(bind, checkfirst=True)
    PaperOrder.__table__.drop(bind, checkfirst=True)
