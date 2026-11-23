"""An abstaining adversarial review. Contradictory findings stay.

Revision ID: 0122_agent_adversarial
Revises: 0121_agent_validations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AgentAdversarial

revision = "0122_agent_adversarial"
down_revision = "0121_agent_validations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AgentAdversarial.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.agent_adversarial TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.agent_adversarial TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.agent_adversarial_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.agent_adversarial")).scalar()
    if rows:
        raise RuntimeError(f"{rows} agent adversarial rows need revision 0122; delete them before downgrading")
    op.drop_table("agent_adversarial", schema="btbs")
