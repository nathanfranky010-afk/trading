"""Allow supported_parser for a spec that has a parser.

Revision ID: 0347_compatible_parser
Revises: 0346_schema_usage
Create Date: 2026-11-29

The old check listed 491, 492, and 493. A stored COMPATIBLE spec uses the
same stake tuple decoder. The application sets supported_parser only when
that spec is seeded or bound. This check only requires a spec number.
"""

import sqlalchemy as sa
from alembic import op

revision = "0347_compatible_parser"
down_revision = "0346_schema_usage"
branch_labels = None
depends_on = None

NAME = "ck_backtest_runs_parser_supported_spec"


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(f"ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(sa.text("ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS parser_supported_spec"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btbs.backtest_runs ADD CONSTRAINT {NAME} "
            "CHECK (supported_parser = false OR spec_version IS NOT NULL)"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    runs = bind.execute(
        sa.text(
            "SELECT count(*) FROM btbs.backtest_runs "
            "WHERE supported_parser AND spec_version NOT IN (491, 492, 493)"
        )
    ).scalar()
    if runs:
        raise RuntimeError(f"{runs} runs need revision 0347; clear those btbs rows before downgrading")
    bind.execute(sa.text(f"ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(
        sa.text(
            f"ALTER TABLE btbs.backtest_runs ADD CONSTRAINT {NAME} "
            "CHECK (supported_parser = false OR spec_version IN (491, 492, 493))"
        )
    )
