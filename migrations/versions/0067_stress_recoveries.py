"""An unevaluated recovery reading. The archive job is not restarted.

Revision ID: 0067_stress_recoveries
Revises: 0066_stress_validations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressRecovery

revision = "0067_stress_recoveries"
down_revision = "0066_stress_validations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressRecovery.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_recoveries TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_recoveries TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_recoveries_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_recoveries")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress recoveries need revision 0067; delete them before downgrading")
    op.drop_table("stress_recoveries", schema="btbs")
