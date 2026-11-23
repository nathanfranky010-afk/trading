"""An untransitioned suspension. No release is restored.

Revision ID: 0101_paper_release_suspensions
Revises: 0100_paper_release_validations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseSuspension

revision = "0101_paper_release_suspensions"
down_revision = "0100_paper_release_validations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseSuspension.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_suspensions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_suspensions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_suspensions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_suspensions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release suspensions need revision 0101; delete them before downgrading")
    op.drop_table("paper_release_suspensions", schema="btbs")
