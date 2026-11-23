"""Unauthorized monitoring assurance. No monitor is certified.

Revision ID: 0254_adaptive_assurance
Revises: 0253_adaptive_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveAssurance

revision = "0254_adaptive_assurance"
down_revision = "0253_adaptive_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring assurance rows need revision 0254; delete them before downgrading")
    op.drop_table("adaptive_assurance", schema="btbs")
