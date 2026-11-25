"""Widen runtime decisions and store the metadata hash. No trading authority is added.

Revision ID: 0337_runtime_decoder_status
Revises: 0336_runtime_decoders
Create Date: 2026-11-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0337_runtime_decoder_status"
down_revision = "0336_runtime_decoders"
branch_labels = None
depends_on = None

NAME = "ck_runtime_decoders_status_known"
STATUSES = (
    "DISCOVERED",
    "METADATA_FETCHED",
    "VALIDATING",
    "COMPATIBLE",
    "INCOMPATIBLE",
    "QUARANTINED",
)


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE btis.runtime_decoders ADD COLUMN IF NOT EXISTS metadata_sha256 TEXT"))
    bind.execute(sa.text(f"ALTER TABLE btis.runtime_decoders DROP CONSTRAINT IF EXISTS {NAME}"))
    listed = ", ".join(f"'{status}'" for status in STATUSES)
    bind.execute(sa.text(f"ALTER TABLE btis.runtime_decoders ADD CONSTRAINT {NAME} CHECK (status IN ({listed}))"))


def downgrade() -> None:
    bind = op.get_bind()
    other = bind.execute(
        sa.text(
            "SELECT count(*) FROM btis.runtime_decoders "
            "WHERE status NOT IN ('COMPATIBLE', 'INCOMPATIBLE') OR metadata_sha256 IS NOT NULL"
        )
    ).scalar()
    if other:
        raise RuntimeError(f"{other} runtime_decoders rows need revision 0337_runtime_decoder_status; delete them before downgrading")
    bind.execute(sa.text(f"ALTER TABLE btis.runtime_decoders DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btis.runtime_decoders ADD CONSTRAINT {NAME} "
            "CHECK (status IN ('COMPATIBLE', 'INCOMPATIBLE'))"
        )
    )
    bind.execute(sa.text("ALTER TABLE btis.runtime_decoders DROP COLUMN IF EXISTS metadata_sha256"))
