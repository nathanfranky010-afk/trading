"""Unrun release simulation. A clear scan is not a release simulation.

Revision ID: 0201_release_simulations
Revises: 0200_release_recertifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseSimulation

revision = "0201_release_simulations"
down_revision = "0200_release_recertifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseSimulation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_simulations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_simulations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_simulations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_simulations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release simulation rows need revision 0201; delete them before downgrading")
    op.drop_table("release_simulations", schema="btbs")
