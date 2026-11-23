"""Release decision. This version does not accept the candidate.

Revision ID: 0322_platform_decision
Revises: 0321_platform_handover
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformDecision

revision = "0322_platform_decision"
down_revision = "0321_platform_handover"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformDecision.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_decisions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_decisions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_decisions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_decisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_decisions rows need revision 0322_platform_decision; delete them before downgrading")
    op.drop_table("platform_decisions", schema="btbs")
