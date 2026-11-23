"""A refused risk-model promotion. A lower estimated loss does not activate a policy.

Revision ID: 0068_stress_promotions
Revises: 0067_stress_recoveries
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressPromotion

revision = "0068_stress_promotions"
down_revision = "0067_stress_recoveries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressPromotion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_promotions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_promotions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_promotions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_promotions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress promotions need revision 0068; delete them before downgrading")
    op.drop_table("stress_promotions", schema="btbs")
