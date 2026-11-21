"""BTBS quote-priced runs: run identity, quoted fills, spec 492, equity cash.

0005 creates `btbs` from the current models, so a database built from base already has these columns
and constraints. Every column uses IF NOT EXISTS, and every changed check is dropped and added again.

Revision ID: 0008_btbs_runs
Revises: 0007_correlation_evidence
Create Date: 2026-11-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_btbs_runs"
down_revision = "0007_correlation_evidence"
branch_labels = None
depends_on = None

COLUMNS = {
    "backtest_runs": (
        ("run_key", "TEXT"),
        ("strategy", "TEXT"),
        ("strategy_version", "TEXT"),
        ("strategy_config", "JSONB"),
        ("netuids", "JSONB"),
        ("from_block", "BIGINT"),
        ("to_block", "BIGINT"),
        ("initial_capital_rao", "NUMERIC(78, 0)"),
        ("order_size_rao", "NUMERIC(78, 0)"),
        ("execution_model", "TEXT"),
        ("final_value_rao", "NUMERIC(78, 0)"),
        ("net_pnl_rao", "NUMERIC(78, 0)"),
        ("total_return", "NUMERIC(38, 18)"),
        ("error", "TEXT"),
    ),
    "backtest_fills": (
        ("tao_rao", "NUMERIC(78, 0)"),
        ("quote_block", "BIGINT"),
        ("quote_direction", "TEXT"),
        ("quote_size_rao", "NUMERIC(78, 0)"),
        ("spot_rao", "NUMERIC(78, 0)"),
        ("cost_vs_spot_rao", "NUMERIC(78, 0)"),
        ("model_version", "TEXT"),
    ),
    "backtest_equity_points": (
        ("block_number", "BIGINT"),
        ("cash_tao_rao", "NUMERIC(78, 0)"),
    ),
}

CHECKS = (
    (
        "backtest_runs",
        "ck_backtest_runs_fidelity_known",
        "fidelity_label IN ('restricted-fixture-replay', 'unverified-warehouse', 'quoted-warehouse-replay')",
    ),
    ("backtest_runs", "ck_backtest_runs_parser_supported_spec", "supported_parser = false OR spec_version IN (491, 492)"),
    ("backtest_runs", "ck_backtest_runs_failure_explained", "status <> 'failed' OR error IS NOT NULL"),
    ("backtest_runs", "ck_backtest_runs_initial_capital_rao_nonneg", "initial_capital_rao IS NULL OR initial_capital_rao >= 0"),
    ("backtest_runs", "ck_backtest_runs_order_size_rao_nonneg", "order_size_rao IS NULL OR order_size_rao >= 0"),
    ("backtest_runs", "ck_backtest_runs_final_value_rao_nonneg", "final_value_rao IS NULL OR final_value_rao >= 0"),
    ("backtest_orders", "ck_backtest_orders_status_known", "status IN ('intent', 'filled', 'rejected', 'cancelled')"),
    ("backtest_fills", "ck_backtest_fills_quality_known", "quality IN ('not_observed', 'fixture', 'runtime_quote')"),
    (
        "backtest_fills",
        "ck_backtest_fills_quoted_fill_complete",
        "quality <> 'runtime_quote' OR (quantity_rao IS NOT NULL AND tao_rao IS NOT NULL AND quote_block IS NOT NULL)",
    ),
    ("backtest_fills", "ck_backtest_fills_tao_rao_nonneg", "tao_rao IS NULL OR tao_rao >= 0"),
    ("backtest_fills", "ck_backtest_fills_spot_rao_nonneg", "spot_rao IS NULL OR spot_rao >= 0"),
)

PREVIOUS = (
    ("backtest_runs", "ck_backtest_runs_fidelity_known", "fidelity_label IN ('restricted-fixture-replay', 'unverified-warehouse')"),
    ("backtest_runs", "ck_backtest_runs_parser_only_for_491", "supported_parser = false OR spec_version = 491"),
    ("backtest_orders", "ck_backtest_orders_status_known", "status IN ('intent', 'rejected', 'cancelled')"),
    ("backtest_fills", "ck_backtest_fills_quality_known", "quality IN ('not_observed', 'fixture')"),
)


def upgrade() -> None:
    bind = op.get_bind()
    for table, columns in COLUMNS.items():
        for name, kind in columns:
            bind.execute(sa.text(f"ALTER TABLE btbs.{table} ADD COLUMN IF NOT EXISTS {name} {kind}"))
    bind.execute(sa.text("ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS ck_backtest_runs_parser_only_for_491"))
    for table, name, rule in CHECKS:
        bind.execute(sa.text(f"ALTER TABLE btbs.{table} DROP CONSTRAINT IF EXISTS {name}"))
        bind.execute(sa.text(f"ALTER TABLE btbs.{table} ADD CONSTRAINT {name} CHECK ({rule})"))
    bind.execute(sa.text("ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS uq_backtest_runs_run_key"))
    bind.execute(sa.text("ALTER TABLE btbs.backtest_runs ADD CONSTRAINT uq_backtest_runs_run_key UNIQUE (run_key)"))


def downgrade() -> None:
    bind = op.get_bind()
    runs = bind.execute(
        sa.text(
            "SELECT count(*) FROM btbs.backtest_runs WHERE fidelity_label NOT IN ('restricted-fixture-replay', 'unverified-warehouse') "
            "OR (supported_parser AND spec_version IS DISTINCT FROM 491)"
        )
    ).scalar()
    orders = bind.execute(sa.text("SELECT count(*) FROM btbs.backtest_orders WHERE status = 'filled'")).scalar()
    fills = bind.execute(sa.text("SELECT count(*) FROM btbs.backtest_fills WHERE quality = 'runtime_quote'")).scalar()
    if runs or orders or fills:
        raise RuntimeError(
            f"{runs} runs, {orders} orders, and {fills} fills need revision 0008; delete those btbs rows before downgrading"
        )
    bind.execute(sa.text("ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS uq_backtest_runs_run_key"))
    for table, name, _rule in CHECKS:
        bind.execute(sa.text(f"ALTER TABLE btbs.{table} DROP CONSTRAINT IF EXISTS {name}"))
    for table, name, rule in PREVIOUS:
        bind.execute(sa.text(f"ALTER TABLE btbs.{table} ADD CONSTRAINT {name} CHECK ({rule})"))
    for table, columns in COLUMNS.items():
        for name, _kind in columns:
            bind.execute(sa.text(f"ALTER TABLE btbs.{table} DROP COLUMN IF EXISTS {name}"))
