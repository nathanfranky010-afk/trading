"""Walk-forward folds keep the holdout out and purge a label that reaches the test. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import bind
from app.backtesting.walk_store import persist_walk
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import BacktestRun, BacktestValidationFold

WHEN = datetime(2026, 11, 22, 21, 25, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_folds_purge_the_boundary_and_leave_the_holdout_outside() -> None:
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
                runs_before = session.scalar(select(func.count()).select_from(BacktestRun))
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                bound = {row.name: row for row in bind(session, dataset, WHEN)}
                with pytest.raises(ConfigError, match="blocked hypothesis"):
                    persist_walk(
                        session,
                        dataset,
                        bound["mean_reversion"],
                        mode="expanding",
                        train_blocks=2000,
                        test_blocks=1000,
                        label_horizon=1,
                        observed_at=WHEN,
                    )
                run = persist_walk(
                    session,
                    dataset,
                    bound["momentum"],
                    mode="expanding",
                    train_blocks=2000,
                    test_blocks=1000,
                    label_horizon=1,
                    observed_at=WHEN,
                )
                again = persist_walk(
                    session,
                    dataset,
                    bound["momentum"],
                    mode="expanding",
                    train_blocks=2000,
                    test_blocks=1000,
                    label_horizon=1,
                    observed_at=WHEN,
                )
                assert again.id == run.id
                assert run.execution_enabled is False and run.result_is_performance is False
                assert run.to_block == CHECKPOINT - 1
                assert run.strategy_config["holdout_block"] == CHECKPOINT
                assert run.strategy_config["out_of_sample_equity_tao_rao"] is None
                folds = list(
                    session.scalars(
                        select(BacktestValidationFold)
                        .where(BacktestValidationFold.run_id == run.id)
                        .order_by(BacktestValidationFold.fold_index)
                    )
                )
                assert len(folds) == 4
                for earlier, later in zip(folds, folds[1:]):
                    assert earlier.test_end_block < later.test_start_block
                for fold in folds:
                    assert fold.test_end_block < CHECKPOINT
                    assert fold.parameters["purged_blocks"] == [fold.test_start_block - 1]
                    assert fold.parameters["ema_fast"] == 12 and fold.parameters["ema_slow"] == 26
                    assert fold.parameters["test_pnl_tao_rao"] is None
                    assert fold.train_end_block < fold.test_start_block
                rolling = persist_walk(
                    session,
                    dataset,
                    bound["momentum"],
                    mode="rolling",
                    train_blocks=2000,
                    test_blocks=1000,
                    label_horizon=1,
                    observed_at=WHEN,
                )
                assert rolling.id != run.id
                assert session.scalar(select(func.count()).select_from(BacktestRun)) == runs_before + 2
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_runs")).scalar_one() == 2
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_validation_folds")).scalar_one() == 0
    finally:
        engine.dispose()
