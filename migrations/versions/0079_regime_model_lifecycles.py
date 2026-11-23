"""An unregistered model lifecycle. No replacement is activated.

Revision ID: 0079_regime_model_lifecycles
Revises: 0078_regime_comparisons
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeModelLifecycle

revision = "0079_regime_model_lifecycles"
down_revision = "0078_regime_comparisons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeModelLifecycle.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_model_lifecycles TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_model_lifecycles TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_model_lifecycles_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_model_lifecycles")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime model lifecycles need revision 0079; delete them before downgrading")
    op.drop_table("regime_model_lifecycles", schema="btbs")
