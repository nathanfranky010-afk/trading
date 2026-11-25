"""Historical replay rows. They do not share the real-time worker and cannot sign.

Revision ID: 0339_paper_replay
Revises: 0338_paper_simulation
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btps import PaperReplayAttempt, PaperReplayRun

revision = "0339_paper_replay"
down_revision = "0338_paper_simulation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReplayRun.__table__.create(bind, checkfirst=True)
    PaperReplayAttempt.__table__.create(bind, checkfirst=True)
    for table in ("paper_replay_runs", "paper_replay_attempts"):
        bind.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON btps.{table} TO btis_writer"))
        bind.execute(sa.text(f"GRANT SELECT ON btps.{table} TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btps TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    attempts = bind.execute(sa.text("SELECT count(*) FROM btps.paper_replay_attempts")).scalar()
    runs = bind.execute(sa.text("SELECT count(*) FROM btps.paper_replay_runs")).scalar()
    if attempts or runs:
        raise RuntimeError("paper replay rows need revision 0339_paper_replay; clear them before downgrading")
    op.drop_table("paper_replay_attempts", schema="btps")
    op.drop_table("paper_replay_runs", schema="btps")
