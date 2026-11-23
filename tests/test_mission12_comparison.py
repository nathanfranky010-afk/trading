"""Ready rules share one window. A mismatched run is refused. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.compare import StrategyRun, compare
from app.backtesting.comparison import persist_comparison
from app.backtesting.dataset import Request, build
from app.backtesting.execution.runtime_quote import MODEL_VERSION
from app.backtesting.hypotheses import bind
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block

WHEN = datetime(2026, 11, 22, 21, 30, tzinfo=timezone.utc)
CHECKPOINT = 9_555_569
CAPITAL = 100_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_ready_rules_align_and_a_mismatch_is_refused() -> None:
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
                bound = {row.name: row for row in bind(session, dataset, WHEN)}
                with pytest.raises(ConfigError, match="blocked hypothesis"):
                    persist_comparison(
                        session,
                        dataset,
                        (bound["hold_tao"], bound["mean_reversion"]),
                        initial_capital_rao=CAPITAL,
                        observed_at=WHEN,
                    )
                stored = persist_comparison(
                    session,
                    dataset,
                    (bound["hold_tao"], bound["buy_and_hold"], bound["momentum"]),
                    initial_capital_rao=CAPITAL,
                    observed_at=WHEN,
                )
                again = persist_comparison(
                    session,
                    dataset,
                    (bound["hold_tao"], bound["buy_and_hold"], bound["momentum"]),
                    initial_capital_rao=CAPITAL,
                    observed_at=WHEN,
                )
                assert again.id == stored.id
                assert stored.names == ["hold_tao", "buy_and_hold", "momentum"]
                assert stored.from_block == 9_549_351 and stored.to_block == CHECKPOINT
                assert stored.initial_capital_rao == CAPITAL
                assert stored.execution_model == MODEL_VERSION
                assert stored.fee_rate is None
                assert stored.execution_enabled is False and stored.result_is_performance is False
                assert len(stored.pairs) == 3
                assert all(pair["return_diff"] is None and pair["difference_stderr"] is None for pair in stored.pairs)
                base = StrategyRun(
                    "hold_tao",
                    "0",
                    dataset.from_block,
                    dataset.to_block,
                    dataset.checksum,
                    (),
                    CAPITAL,
                    None,
                    None,
                    MODEL_VERSION,
                    "regimes_absent",
                    None,
                    None,
                    {},
                )
                other = StrategyRun(
                    "buy_and_hold",
                    "0",
                    dataset.from_block,
                    dataset.to_block,
                    dataset.checksum,
                    (),
                    CAPITAL,
                    None,
                    None,
                    "other-model",
                    "regimes_absent",
                    None,
                    None,
                    {},
                )
                with pytest.raises(ConfigError, match="not aligned"):
                    compare((base, other), evaluation="exploratory", config_hash=dataset.checksum)
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_comparisons")).scalar_one() == 0
    finally:
        engine.dispose()
