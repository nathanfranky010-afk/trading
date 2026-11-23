"""A failed certification reading. Live execution stays unauthorized.

Revision ID: 0080_regime_certifications
Revises: 0079_regime_model_lifecycles
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeCertification

revision = "0080_regime_certifications"
down_revision = "0079_regime_model_lifecycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime certifications need revision 0080; delete them before downgrading")
    op.drop_table("regime_certifications", schema="btbs")
