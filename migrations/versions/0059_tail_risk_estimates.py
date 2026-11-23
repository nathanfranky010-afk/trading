"""An unevaluated tail-risk reading. No confidence level is chosen.

Revision ID: 0059_tail_risk_estimates
Revises: 0058_stress_datasets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TailRiskEstimate

revision = "0059_tail_risk_estimates"
down_revision = "0058_stress_datasets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TailRiskEstimate.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.tail_risk_estimates TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.tail_risk_estimates TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.tail_risk_estimates_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.tail_risk_estimates")).scalar()
    if rows:
        raise RuntimeError(f"{rows} tail risk estimates need revision 0059; delete them before downgrading")
    op.drop_table("tail_risk_estimates", schema="btbs")
