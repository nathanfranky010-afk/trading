"""A champion comparison with no champion. No capital is posted.

Revision ID: 0042_champion_comparisons
Revises: 0041_research_improvements
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ChampionComparison

revision = "0042_champion_comparisons"
down_revision = "0041_research_improvements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ChampionComparison.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.champion_comparisons TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.champion_comparisons TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.champion_comparisons_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.champion_comparisons")).scalar()
    if rows:
        raise RuntimeError(f"{rows} champion comparisons need revision 0042; delete them before downgrading")
    op.drop_table("champion_comparisons", schema="btbs")
