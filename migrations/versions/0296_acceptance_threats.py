"""Unevaluated threat reading. No likelihood is stored.

Revision ID: 0296_acceptance_threats
Revises: 0295_reliability_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceThreat

revision = "0296_acceptance_threats"
down_revision = "0295_reliability_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceThreat.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_threats TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_threats TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_threats_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_threats")).scalar()
    if rows:
        raise RuntimeError(f"{rows} threat rows need revision 0296_acceptance_threats; delete them before downgrading")
    op.drop_table("acceptance_threats", schema="btbs")
