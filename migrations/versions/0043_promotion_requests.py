"""A refused promotion. No account is opened.

Revision ID: 0043_promotion_requests
Revises: 0042_champion_comparisons
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PromotionRequest

revision = "0043_promotion_requests"
down_revision = "0042_champion_comparisons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PromotionRequest.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.promotion_requests TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.promotion_requests TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.promotion_requests_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.promotion_requests")).scalar()
    if rows:
        raise RuntimeError(f"{rows} promotion requests need revision 0043; delete them before downgrading")
    op.drop_table("promotion_requests", schema="btbs")
