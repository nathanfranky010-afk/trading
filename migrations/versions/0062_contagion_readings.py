"""An unavailable contagion reading. A correlation is not a cause.

Revision ID: 0062_contagion_readings
Revises: 0061_liquidity_crisis
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ContagionReading

revision = "0062_contagion_readings"
down_revision = "0061_liquidity_crisis"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ContagionReading.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.contagion_readings TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.contagion_readings TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.contagion_readings_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.contagion_readings")).scalar()
    if rows:
        raise RuntimeError(f"{rows} contagion readings need revision 0062; delete them before downgrading")
    op.drop_table("contagion_readings", schema="btbs")
