"""Failed risk reading. An approval is not checked.

Revision ID: 0299_acceptance_risk
Revises: 0298_acceptance_agents
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceRisk

revision = "0299_acceptance_risk"
down_revision = "0298_acceptance_agents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceRisk.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_risk TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_risk TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_risk_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_risk")).scalar()
    if rows:
        raise RuntimeError(f"{rows} risk authority rows need revision 0299_acceptance_risk; delete them before downgrading")
    op.drop_table("acceptance_risk", schema="btbs")
