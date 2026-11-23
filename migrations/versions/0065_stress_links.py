"""A refused BTRS and BTPS link. No account is opened.

Revision ID: 0065_stress_links
Revises: 0064_protection_readings
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressLink

revision = "0065_stress_links"
down_revision = "0064_protection_readings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressLink.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_links TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_links TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_links_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_links")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress links need revision 0065; delete them before downgrading")
    op.drop_table("stress_links", schema="btbs")
