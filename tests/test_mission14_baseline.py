"""Baselines stay insufficient while no test P&L is stored. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.baseline import freeze
from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import bind
from app.backtesting.robustness import NOTE
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import BacktestRun
from app.database.models.btps import PaperAccount
from app.database.models.btes import ExecutionOrder

WHEN = datetime(2026, 11, 22, 22, 13, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_baseline_stays_insufficient_and_does_not_copy_a_run() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bind(session, dataset, WHEN)
                with pytest.raises(ConfigError, match="operator"):
                    freeze(session, dataset, "  ", WHEN)
                rows = {row.hypothesis_name: row for row in freeze(session, dataset, "research-operator", WHEN)}
                again = {row.hypothesis_name: row for row in freeze(session, dataset, "research-operator", WHEN)}
                assert set(rows) == {"hold_tao", "buy_and_hold", "momentum", "mean_reversion"}
                assert all(again[name].id == rows[name].id for name in rows)
                assert all(row.status == "INSUFFICIENT_DATA" for row in rows.values())
                assert all(row.reference_pnl_rao is None for row in rows.values())
                assert all(row.reason == "no test P&L is stored" for row in rows.values())
                assert all(row.dataset_checksum == dataset.checksum for row in rows.values())
                assert all(row.checkpoint_block == CHECKPOINT and row.holdout_scored is False for row in rows.values())
                assert all(row.min_closed_trades == 2 and row.journal_entries == 0 for row in rows.values())
                assert all(row.note == NOTE and row.execution_enabled is False for row in rows.values())
                assert "19248739" not in rows["buy_and_hold"].reason
                stored_loss = session.scalar(select(BacktestRun.net_pnl_rao).where(BacktestRun.id == 82))
                assert stored_loss == -19_248_739
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.monitoring_baselines")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
    finally:
        engine.dispose()
