"""The four baselines bind to an accepted dataset. The write rolls back."""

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
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import ResearchHypothesis
from app.database.models.btss import Strategy, StrategySignal, StrategyVersion
from app.strategy.baselines import HoldTao
from app.strategy.ml import MachineLearningStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.registry import Registry

WHEN = datetime(2026, 11, 22, 21, 13, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_baselines_bind_to_the_dataset_and_stay_unvalidated() -> None:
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
                signals = session.scalar(select(func.count()).select_from(StrategySignal))
                versions = session.scalar(select(func.count()).select_from(StrategyVersion))
                first = session.scalar(select(func.min(Block.block_number)))
                dataset = build(session, Request(first, CHECKPOINT), WHEN)
                rows = {row.name: row for row in bind(session, dataset, WHEN)}
                assert set(rows) == {"hold_tao", "buy_and_hold", "momentum", "mean_reversion"}
                assert rows["hold_tao"].state == "ready" and rows["buy_and_hold"].state == "ready"
                assert rows["momentum"].state == "ready"
                assert rows["momentum"].parameters["ema_fast"] == "12"
                assert rows["momentum"].config_hash == MomentumStrategy().validate_config({})
                assert rows["mean_reversion"].state == "blocked"
                assert rows["mean_reversion"].blocked_reason == "regimes_absent"
                for row in rows.values():
                    assert row.execution_enabled is False and row.result_is_performance is False
                    assert row.dataset_id == dataset.id
                again = bind(session, dataset, WHEN)
                assert [row.id for row in again] == [rows[row.name].id for row in again]
                rejected = build(session, Request(first, CHECKPOINT + 1), WHEN)
                with pytest.raises(ConfigError, match="rejected dataset"):
                    bind(session, rejected, WHEN)
                with pytest.raises(ConfigError, match="machine-learning data gate"):
                    MachineLearningStrategy().validate_config({"enabled": True})
                with pytest.raises(ConfigError, match="VALIDATED"):
                    Registry().register(HoldTao(), "VALIDATED")
                for name in rows:
                    stored = session.scalar(select(Strategy).where(Strategy.name == name))
                    assert stored is not None
                    assert stored.status == "RESEARCH" and stored.validation_status == "UNVALIDATED"
                assert session.scalar(select(func.count()).select_from(StrategySignal)) == signals
                assert session.scalar(select(func.count()).select_from(StrategyVersion)) == versions
                assert session.scalar(select(func.count()).select_from(ResearchHypothesis)) == 4
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_hypotheses")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
    finally:
        engine.dispose()
