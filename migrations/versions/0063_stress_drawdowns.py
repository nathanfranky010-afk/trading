"""An insufficient drawdown reading. No high-water mark is stored.

Revision ID: 0063_stress_drawdowns
Revises: 0062_contagion_readings
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressDrawdown

revision = "0063_stress_drawdowns"
down_revision = "0062_contagion_readings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressDrawdown.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_drawdowns TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_drawdowns TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_drawdowns_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_drawdowns")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress drawdowns need revision 0063; delete them before downgrading")
    op.drop_table("stress_drawdowns", schema="btbs")
