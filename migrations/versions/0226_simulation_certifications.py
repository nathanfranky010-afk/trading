"""Unauthorized model certification. No strategy is certified.

Revision ID: 0226_simulation_certifications
Revises: 0225_simulation_capacity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationCertification

revision = "0226_simulation_certifications"
down_revision = "0225_simulation_capacity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} model certification rows need revision 0226_simulation_certifications; delete them before downgrading")
    op.drop_table("simulation_certifications", schema="btbs")
