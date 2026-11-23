"""A refused paper activation. The release stays rejected.

Revision ID: 0099_paper_release_activations
Revises: 0098_paper_release_canaries
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseActivation

revision = "0099_paper_release_activations"
down_revision = "0098_paper_release_canaries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseActivation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_activations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_activations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_activations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_activations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release activations need revision 0099; delete them before downgrading")
    op.drop_table("paper_release_activations", schema="btbs")
