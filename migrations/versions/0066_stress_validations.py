"""An unvalidated model reading. An implementation is not compared with itself.

Revision ID: 0066_stress_validations
Revises: 0065_stress_links
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StressValidation

revision = "0066_stress_validations"
down_revision = "0065_stress_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StressValidation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.stress_validations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.stress_validations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.stress_validations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.stress_validations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stress validations need revision 0066; delete them before downgrading")
    op.drop_table("stress_validations", schema="btbs")
