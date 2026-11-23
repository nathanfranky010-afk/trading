"""Certification requirements. A missing test is stored unevaluated.

Revision ID: 0037_certification_requirements
Revises: 0036_monitoring_lifecycles
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import CertificationRequirement, CertificationResult

revision = "0037_certification_requirements"
down_revision = "0036_monitoring_lifecycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    CertificationRequirement.__table__.create(bind)
    CertificationResult.__table__.create(bind)
    for table in ("certification_requirements", "certification_results"):
        bind.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.{table} TO btis_writer"))
        bind.execute(sa.text(f"GRANT SELECT ON btbs.{table} TO btis_reader"))
        bind.execute(sa.text(f"GRANT USAGE, SELECT ON SEQUENCE btbs.{table}_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    for table in ("certification_results", "certification_requirements"):
        rows = bind.execute(sa.text(f"SELECT count(*) FROM btbs.{table}")).scalar()
        if rows:
            raise RuntimeError(f"{rows} {table} rows need revision 0037; delete them before downgrading")
    op.drop_table("certification_results", schema="btbs")
    op.drop_table("certification_requirements", schema="btbs")
