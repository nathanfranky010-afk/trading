"""Unrun adversarial testing. A clear scan is not a completed test.

Revision ID: 0175_security_tests
Revises: 0174_security_monitoring
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityTest

revision = "0175_security_tests"
down_revision = "0174_security_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityTest.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_tests TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_tests TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_tests_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_tests")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security test rows need revision 0175; delete them before downgrading")
    op.drop_table("security_tests", schema="btbs")
