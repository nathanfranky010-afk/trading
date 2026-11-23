"""Unauthorized reliability assurance. Operations are not certified.

Revision ID: 0295_reliability_assurance
Revises: 0294_reliability_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityAssurance

revision = "0295_reliability_assurance"
down_revision = "0294_reliability_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} reliability assurance rows need revision 0295; delete them before downgrading")
    op.drop_table("reliability_assurance", schema="btbs")
