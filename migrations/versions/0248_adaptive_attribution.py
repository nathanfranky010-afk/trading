"""Unevaluated attribution reading. No cause is confirmed.

Revision ID: 0248_adaptive_attribution
Revises: 0247_adaptive_signals
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveAttribution

revision = "0248_adaptive_attribution"
down_revision = "0247_adaptive_signals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveAttribution.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_attribution TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_attribution TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_attribution_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_attribution")).scalar()
    if rows:
        raise RuntimeError(f"{rows} attribution rows need revision 0248_adaptive_attribution; delete them before downgrading")
    op.drop_table("adaptive_attribution", schema="btbs")
