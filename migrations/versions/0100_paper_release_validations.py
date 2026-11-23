"""Unevaluated continuous validation. Run 82 is not drift.

Revision ID: 0100_paper_release_validations
Revises: 0099_paper_release_activations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseValidation

revision = "0100_paper_release_validations"
down_revision = "0099_paper_release_activations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseValidation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_validations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_validations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_validations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_validations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release validations need revision 0100; delete them before downgrading")
    op.drop_table("paper_release_validations", schema="btbs")
