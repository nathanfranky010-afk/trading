"""Stored equity keeps Sharpe empty, and the reshuffle note is stored with the sample. The write rolls back."""

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.robustness import NOTE
from app.backtesting.sample_store import record_sample
from app.config.loader import environment_value, project_root
from app.database.models.btbs import BacktestMetric, BacktestWarning

RUN = 82


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_sharpe_stays_empty_and_the_resample_note_is_stored() -> None:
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
                sample = record_sample(session, RUN)
                assert sample.closed_trades == 1
                assert sample.note == NOTE
                assert "does not predict a later return" in sample.note
                assert "sharing one pool" in sample.note
                again = record_sample(session, RUN)
                assert again.note == sample.note
                warnings = list(
                    session.scalars(select(BacktestWarning).where(BacktestWarning.run_id == RUN, BacktestWarning.code == "resample"))
                )
                assert len(warnings) == 1 and warnings[0].detail == NOTE
                sharpe = session.scalar(select(BacktestMetric).where(BacktestMetric.run_id == RUN, BacktestMetric.name == "sharpe"))
                sortino = session.scalar(select(BacktestMetric).where(BacktestMetric.run_id == RUN, BacktestMetric.name == "sortino"))
                assert sharpe is not None and sortino is not None
                assert sharpe.applicable is False and sharpe.value is None
                assert sortino.applicable is False and sortino.value is None
                empty = record_sample(session, 80)
                assert empty.closed_trades == 0 and empty.note == NOTE
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_warnings WHERE code = 'resample'")).scalar_one() == 0
            assert connection.execute(
                text("SELECT count(*) FROM btbs.backtest_metrics WHERE run_id = 82 AND name = 'sharpe'")
            ).scalar_one() == 1
    finally:
        engine.dispose()
