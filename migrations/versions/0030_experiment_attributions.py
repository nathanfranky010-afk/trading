"""Attribution for an empty paper experiment. No return is filled in.

Revision ID: 0030_experiment_attributions
Revises: 0029_paper_experiments
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ExperimentAttribution

revision = "0030_experiment_attributions"
down_revision = "0029_paper_experiments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ExperimentAttribution.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.experiment_attributions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.experiment_attributions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.experiment_attributions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.experiment_attributions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} experiment attributions need revision 0030; delete them before downgrading")
    op.drop_table("experiment_attributions", schema="btbs")
