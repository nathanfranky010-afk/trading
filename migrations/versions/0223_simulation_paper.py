"""Unauthorized paper reading. No account is opened.

Revision ID: 0223_simulation_paper
Revises: 0222_simulation_backtests
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationPaper

revision = "0223_simulation_paper"
down_revision = "0222_simulation_backtests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationPaper.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_paper TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_paper TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_paper_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_paper")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper reading rows need revision 0223_simulation_paper; delete them before downgrading")
    op.drop_table("simulation_paper", schema="btbs")
