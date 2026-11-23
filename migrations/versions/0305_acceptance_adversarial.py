"""Unrun adversarial test. No fault is injected.

Revision ID: 0305_acceptance_adversarial
Revises: 0304_acceptance_monitoring
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceAdversarial

revision = "0305_acceptance_adversarial"
down_revision = "0304_acceptance_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceAdversarial.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_adversarial TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_adversarial TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_adversarial_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_adversarial")).scalar()
    if rows:
        raise RuntimeError(f"{rows} adversarial rows need revision 0305_acceptance_adversarial; delete them before downgrading")
    op.drop_table("acceptance_adversarial", schema="btbs")
