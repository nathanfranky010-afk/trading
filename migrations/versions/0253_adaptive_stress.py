"""Unrun drift test. A clear scan is not a drift test.

Revision ID: 0253_adaptive_stress
Revises: 0252_adaptive_certifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveStress

revision = "0253_adaptive_stress"
down_revision = "0252_adaptive_certifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} drift test rows need revision 0253; delete them before downgrading")
    op.drop_table("adaptive_stress", schema="btbs")
