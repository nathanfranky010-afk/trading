"""An ineligible quality package. The fingerprint is the refusal.

Revision ID: 0137_qa_packages
Revises: 0136_qa_drift
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaPackage

revision = "0137_qa_packages"
down_revision = "0136_qa_drift"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaPackage.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_packages TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_packages TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_packages_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_packages")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality packages need revision 0137; delete them before downgrading")
    op.drop_table("qa_packages", schema="btbs")
