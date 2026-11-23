"""The simulations page shows a stored experiment and leaves an empty run empty. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.config.loader import environment_value
from app.database.models.btbs import (
    BacktestOptimizationTrial,
    BacktestRun,
    BacktestValidationFold,
    ResearchComparison,
    ResearchDataset,
    ResearchHypothesis,
)

WHEN = datetime(2026, 11, 22, 21, 32, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_page_shows_stored_rows_and_an_empty_run_stays_empty() -> None:
    url = _url()
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
                before = client.get("/btbs")
                assert before.status_code == 200
                assert "No stored experiment." in before.text
                assert 'method="post"' not in before.text
                empty = client.get("/btbs", params={"run": 82})
                assert "No stored fold." in empty.text
                assert "No stored trial." in empty.text
                dataset = ResearchDataset(
                    version="m12-dataset-v1",
                    status="accepted",
                    from_block=9_549_351,
                    to_block=9_555_569,
                    checkpoint_block=9_555_569,
                    features=["blocks"],
                    coverage={"regimes": {"rows": 0}},
                    checksum="page-dataset",
                    built_at=WHEN,
                    execution_enabled=False,
                )
                session.add(dataset)
                session.flush()
                session.add(
                    ResearchHypothesis(
                        dataset_id=dataset.id,
                        name="momentum",
                        strategy_version="0",
                        config_hash="page-config",
                        hypothesis="Fast EMA above the slow EMA.",
                        features=["market_candles"],
                        parameters={"ema_fast": "12"},
                        eligibility="Open alpha_amm.",
                        entry="BUY when the fast EMA is above the slow EMA.",
                        exit="SELL when the fast EMA falls below the slow EMA.",
                        risk="UNVALIDATED.",
                        execution_assumption="runtime-quote-v1.",
                        state="ready",
                        bound_at=WHEN,
                        execution_enabled=False,
                        result_is_performance=False,
                    )
                )
                session.add(
                    ResearchHypothesis(
                        dataset_id=dataset.id,
                        name="mean_reversion",
                        strategy_version="0",
                        config_hash="page-reversion",
                        hypothesis="Buy a negative z-score.",
                        features=["market_regimes"],
                        parameters={},
                        eligibility="Open alpha_amm.",
                        entry="BUY when z is at or below the entry.",
                        exit="SELL when z is at or above the exit.",
                        risk="UNVALIDATED.",
                        execution_assumption="runtime-quote-v1.",
                        state="blocked",
                        blocked_reason="regimes_absent",
                        bound_at=WHEN,
                        execution_enabled=False,
                        result_is_performance=False,
                    )
                )
                session.add(
                    ResearchComparison(
                        dataset_id=dataset.id,
                        evaluation="exploratory",
                        names=["hold_tao", "buy_and_hold", "momentum"],
                        pairs=[{"left": "hold_tao", "right": "buy_and_hold", "return_diff": None, "difference_stderr": None}],
                        execution_model="runtime-quote-v1",
                        from_block=9_549_351,
                        to_block=9_555_569,
                        initial_capital_rao=100_000_000_000,
                        fee_rate=None,
                        checksum="page-comparison",
                        compared_at=WHEN,
                        execution_enabled=False,
                        result_is_performance=False,
                    )
                )
                run = BacktestRun(
                    status="completed",
                    fidelity_label="unverified-warehouse",
                    started_at=WHEN,
                    completed_at=WHEN,
                    config_hash="page-config",
                    network="finney",
                    supported_parser=False,
                    execution_enabled=False,
                    result_is_performance=False,
                    statement="Training-window parameter search. Not a performance claim. execution_enabled is false.",
                    strategy="momentum",
                    from_block=9_549_351,
                    to_block=9_555_568,
                )
                session.add(run)
                session.flush()
                session.add(
                    BacktestValidationFold(
                        run_id=run.id,
                        fold_index=0,
                        train_start_block=9_549_351,
                        train_end_block=9_551_350,
                        test_start_block=9_551_351,
                        test_end_block=9_552_350,
                        parameters={"ema_fast": 12, "ema_slow": 26, "purged_blocks": [9_551_350], "test_pnl_tao_rao": None},
                    )
                )
                session.add(
                    BacktestOptimizationTrial(
                        run_id=run.id,
                        trial_index=0,
                        config_hash="trial",
                        outcome={"score": "6192", "holdout_score": None},
                        failed=False,
                    )
                )
                session.flush()
                page = client.get("/btbs")
                assert page.status_code == 200
                assert "No stored experiment." not in page.text
                assert "momentum" in page.text and "mean_reversion" in page.text and "regimes_absent" in page.text
                assert "9549351" in page.text and "9555569" in page.text
                assert "hold_tao, buy_and_hold, momentum" in page.text
                assert "withheld" in page.text
                detail = client.get("/btbs", params={"run": run.id})
                assert "No stored fold." not in detail.text
                assert "No stored trial." not in detail.text
                assert "9551351" in detail.text and "6192" in detail.text
                assert client.post("/btbs").status_code == 405
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_comparisons")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.backtest_validation_folds")).scalar_one() == 0
    finally:
        engine.dispose()
