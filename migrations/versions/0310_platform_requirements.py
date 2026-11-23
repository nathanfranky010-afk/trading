"""Incomplete platform requirements. Mission completion is not acceptance.

Revision ID: 0310_platform_requirements
Revises: 0309_acceptance_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformMission, PlatformRequirement

revision = "0310_platform_requirements"
down_revision = "0309_acceptance_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformRequirement.__table__.create(bind)
    PlatformMission.__table__.create(bind)
    for table in ("platform_requirements", "platform_missions"):
        bind.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.{table} TO btis_writer"))
        bind.execute(sa.text(f"GRANT SELECT ON btbs.{table} TO btis_reader"))
        bind.execute(sa.text(f"GRANT USAGE, SELECT ON SEQUENCE btbs.{table}_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    missions = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_missions")).scalar()
    if missions:
        raise RuntimeError(f"{missions} platform_missions rows need revision 0310_platform_requirements; delete them before downgrading")
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_requirements")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_requirements rows need revision 0310_platform_requirements; delete them before downgrading")
    op.drop_table("platform_missions", schema="btbs")
    op.drop_table("platform_requirements", schema="btbs")
