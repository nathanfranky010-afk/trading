"""Failed evidence reading. The hole stays uncertified.

Revision ID: 0300_acceptance_evidence
Revises: 0299_acceptance_risk
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceEvidence

revision = "0300_acceptance_evidence"
down_revision = "0299_acceptance_risk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceEvidence.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_evidence TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_evidence TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_evidence_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_evidence")).scalar()
    if rows:
        raise RuntimeError(f"{rows} evidence rows need revision 0300_acceptance_evidence; delete them before downgrading")
    op.drop_table("acceptance_evidence", schema="btbs")
