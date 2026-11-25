"""Store a hypothesis on strategy version 0. The version row is rewritten in place.

Revision ID: 0342_btss_configuration
Revises: 0341_paper_policy
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0342_btss_configuration"
down_revision = "0341_paper_policy"
branch_labels = None
depends_on = None

_ORIGIN = "ck_strategy_versions_origin_known"
_HYPOTHESIS = "ck_strategy_versions_hypothesis_plain"
_PARENT = "fk_strategy_versions_parent_version_id_strategy_versions"


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE btss.strategy_versions ADD COLUMN IF NOT EXISTS hypothesis TEXT"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_versions ADD COLUMN IF NOT EXISTS origin TEXT"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_versions ADD COLUMN IF NOT EXISTS parent_version_id BIGINT"))
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_versions DROP CONSTRAINT IF EXISTS {_ORIGIN}"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btss.strategy_versions ADD CONSTRAINT {_ORIGIN} "
            "CHECK (origin IS NULL OR origin IN ('HUMAN', 'AI_ASSISTED', 'OPTIMIZER'))"
        )
    )
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_versions DROP CONSTRAINT IF EXISTS {_HYPOTHESIS}"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btss.strategy_versions ADD CONSTRAINT {_HYPOTHESIS} "
            "CHECK (hypothesis IS NULL OR (length(btrim(hypothesis)) > 0 AND position('://' in hypothesis) = 0))"
        )
    )
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_versions DROP CONSTRAINT IF EXISTS {_PARENT}"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btss.strategy_versions ADD CONSTRAINT {_PARENT} "
            "FOREIGN KEY (parent_version_id) REFERENCES btss.strategy_versions (id) ON DELETE RESTRICT"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    filled = bind.execute(
        sa.text(
            "SELECT count(*) FROM btss.strategy_versions "
            "WHERE hypothesis IS NOT NULL OR origin IS NOT NULL OR parent_version_id IS NOT NULL"
        )
    ).scalar()
    if filled:
        raise RuntimeError("strategy configurations need revision 0342_btss_configuration; clear them before downgrading")
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_versions DROP CONSTRAINT IF EXISTS {_PARENT}"))
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_versions DROP CONSTRAINT IF EXISTS {_HYPOTHESIS}"))
    bind.execute(sa.text(f"ALTER TABLE btss.strategy_versions DROP CONSTRAINT IF EXISTS {_ORIGIN}"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_versions DROP COLUMN IF EXISTS parent_version_id"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_versions DROP COLUMN IF EXISTS origin"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_versions DROP COLUMN IF EXISTS hypothesis"))
