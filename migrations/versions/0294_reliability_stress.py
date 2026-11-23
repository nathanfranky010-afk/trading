"""Unrun chaos test. A clear scan is not a chaos test.

Revision ID: 0294_reliability_stress
Revises: 0293_reliability_certs
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityStress

revision = "0294_reliability_stress"
down_revision = "0293_reliability_certs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} chaos rows need revision 0294; delete them before downgrading")
    op.drop_table("reliability_stress", schema="btbs")
