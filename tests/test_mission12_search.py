"""A parameter search scores the training window and stores every attempt. The write rolls back."""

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
from app.backtesting.optimize import Axis, Row, TrainView, search
from app.backtesting.search_store import persist_search
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import BacktestOptimizationTrial, BacktestRun, BacktestWarning

WHEN = datetime(2026, 11, 22, 21, 19, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
TRAIN_END = 9_555_568
AXES = (Axis("ema_fast", 12, 16, 4), Axis("ema_slow", 12, 26, 14))


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_search_stops_at_the_budget_and_leaves_the_holdout_unscored() -> None:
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
                    persist_search(
                        session,
                        dataset,
                        bound["mean_reversion"],
                        train_end=TRAIN_END,
                        axes=AXES,
                        method="grid",
                        budget=2,
                        seed=1,
                        observed_at=WHEN,
                    )
                run = persist_search(
                    session,
                    dataset,
                    bound["momentum"],
                    train_end=TRAIN_END,
                    axes=AXES,
                    method="grid",
                    budget=2,
                    seed=1,
                    observed_at=WHEN,
                )
                again = persist_search(
                    session,
                    dataset,
                    bound["momentum"],
                    train_end=TRAIN_END,
                    axes=AXES,
                    method="grid",
                    budget=2,
                    seed=1,
                    observed_at=WHEN,
                )
                assert again.id == run.id
                assert run.execution_enabled is False and run.result_is_performance is False
                assert run.to_block == TRAIN_END and run.to_block < dataset.to_block
                trials = list(
                    session.scalars(
                        select(BacktestOptimizationTrial)
                        .where(BacktestOptimizationTrial.run_id == run.id)
                        .order_by(BacktestOptimizationTrial.trial_index)
                    )
                )
                assert len(trials) == 2
                assert trials[0].failed is True and trials[0].outcome["score"] is None
                assert trials[0].outcome["holdout_score"] is None
                assert "slow EMA" in trials[0].outcome["reason"]
                assert trials[1].failed is False
                assert trials[1].outcome["score"] == "6192"
                assert trials[1].outcome["holdout_score"] is None
                assert trials[1].outcome["training_fee_rao"] is not None
                assert run.strategy_config["selected_index"] == 1
                warnings = {row.code for row in session.scalars(select(BacktestWarning).where(BacktestWarning.run_id == run.id))}
                assert warnings == {"training_window", "multiple_testing"}
                random_run = persist_search(
                    session,
                    dataset,
                    bound["momentum"],
                    train_end=TRAIN_END,
                    axes=AXES,
                    method="random",
                    budget=4,
                    seed=11,
                    observed_at=WHEN,
                )
                repeat = persist_search(
                    session,
                    dataset,
                    bound["momentum"],
                    train_end=TRAIN_END,
                    axes=AXES,
                    method="random",
                    budget=4,
                    seed=11,
                    observed_at=WHEN,
                )
                assert repeat.id == random_run.id
                drawn = list(
                    session.scalars(
                        select(BacktestOptimizationTrial)
                        .where(BacktestOptimizationTrial.run_id == random_run.id)
                        .order_by(BacktestOptimizationTrial.trial_index)
                    )
                )
                assert len(drawn) == 4
                view = TrainView(tuple(Row(block, 0) for block in range(first, CHECKPOINT + 1)), TRAIN_END)
                fresh = search(view, AXES, lambda _view, _params: None, method="random", budget=4, seed=11)
                repeat_draw = search(view, AXES, lambda _view, _params: None, method="random", budget=4, seed=11)
                assert [trial.params for trial in fresh.trials] == [trial.params for trial in repeat_draw.trials]
                assert [row.outcome["params"] for row in drawn] == [trial.params for trial in fresh.trials]
                assert session.scalar(select(func.count()).select_from(BacktestRun)) == runs_before + 2
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_runs")).scalar_one() == 2
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_optimization_trials")).scalar_one() == 0
    finally:
        engine.dispose()
