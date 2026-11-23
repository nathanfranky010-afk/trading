"""An unobserved stress scenario. No hypothetical path is a chain event.

Revision ID: 0060_stress_scenarios
Revises: 0059_tail_risk_estimates
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressScenario

revision = "0060_stress_scenarios"
down_revision = "0059_tail_risk_estimates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressScenario.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_scenarios TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_scenarios TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_scenarios_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_scenarios")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress scenarios need revision 0060; delete them before downgrading")
    op.drop_table("stress_scenarios", schema="btbs")
