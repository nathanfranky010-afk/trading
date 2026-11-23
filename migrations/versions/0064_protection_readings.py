"""An untransitioned protection reading. Exposure is not increased.

Revision ID: 0064_protection_readings
Revises: 0063_stress_drawdowns
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ProtectionReading

revision = "0064_protection_readings"
down_revision = "0063_stress_drawdowns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ProtectionReading.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.protection_readings TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.protection_readings TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.protection_readings_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.protection_readings")).scalar()
    if rows:
        raise RuntimeError(f"{rows} protection readings need revision 0064; delete them before downgrading")
    op.drop_table("protection_readings", schema="btbs")
