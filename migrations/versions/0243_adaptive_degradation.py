"""Insufficient degradation reading. The journal stays empty.

Revision ID: 0243_adaptive_degradation
Revises: 0242_adaptive_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveDegradation

revision = "0243_adaptive_degradation"
down_revision = "0242_adaptive_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveDegradation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_degradation TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_degradation TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_degradation_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_degradation")).scalar()
    if rows:
        raise RuntimeError(f"{rows} degradation rows need revision 0243_adaptive_degradation; delete them before downgrading")
    op.drop_table("adaptive_degradation", schema="btbs")
