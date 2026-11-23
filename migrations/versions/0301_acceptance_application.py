"""Unevaluated application reading. No injection test is run.

Revision ID: 0301_acceptance_application
Revises: 0300_acceptance_evidence
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceApplication

revision = "0301_acceptance_application"
down_revision = "0300_acceptance_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceApplication.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_application TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_application TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_application_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_application")).scalar()
    if rows:
        raise RuntimeError(f"{rows} application rows need revision 0301_acceptance_application; delete them before downgrading")
    op.drop_table("acceptance_application", schema="btbs")
