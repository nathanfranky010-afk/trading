"""Persist walk-forward folds. A label that reaches the test segment is purged, and the holdout is not a fold."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import MODEL_VERSION
from app.backtesting.walk import Observation, walk
from app.core.errors import ConfigError
from app.database.models.btbs import (
    BacktestRun,
    BacktestValidationFold,
    BacktestWarning,
    ResearchDataset,
    ResearchHypothesis,
)

STATEMENT = (
    "Walk-forward folds on stored blocks. Parameters are frozen before the test segment. "
    "No test P&L was observed. Not a performance claim. execution_enabled is false."
)
FIDELITY = "unverified-warehouse"


def persist_walk(
    session: Session,
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    *,
    mode: str,
    train_blocks: int,
    test_blocks: int,
    label_horizon: int,
    observed_at: datetime,
) -> BacktestRun:
    """Store one fold per test segment. The dataset's last block stays outside every segment."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if hypothesis.dataset_id != dataset.id:
        raise ConfigError("hypothesis dataset")
    if hypothesis.state != "ready" or hypothesis.name != "momentum":
        raise ConfigError("blocked hypothesis")
    if label_horizon < 0:
        raise ConfigError("label horizon")
    if dataset.coverage["blocks"]["gap"] != 0:
        raise ConfigError("range_not_stored")
    key = _key(dataset, hypothesis, mode, train_blocks, test_blocks, label_horizon)
    existing = session.scalar(select(BacktestRun).where(BacktestRun.run_key == key))
    if existing is not None:
        return existing
    holdout = dataset.to_block
    samples = tuple(
        Observation(block, block + label_horizon, 0) for block in range(dataset.from_block, holdout)
    )
    report = walk(
        samples,
        mode=mode,
        train_blocks=train_blocks,
        test_blocks=test_blocks,
        source_version=dataset.version,
        initial_capital_rao=0,
        select=_select(hypothesis),
        score_test=_unobserved,
    )
    if not report.folds:
        raise ConfigError("no fold")
    if any(fold.test_end >= holdout for fold in report.folds):
        raise ConfigError("holdout")
    run = BacktestRun(
        status="completed",
        fidelity_label=FIDELITY,
        started_at=observed_at,
        completed_at=observed_at,
        config_hash=hypothesis.config_hash,
        seed=0,
        network="finney",
        spec_version=None,
        supported_parser=False,
        execution_enabled=False,
        result_is_performance=False,
        statement=STATEMENT,
        run_key=key,
        strategy=hypothesis.name,
        strategy_version=hypothesis.strategy_version,
        strategy_config={
            "mode": mode,
            "train_blocks": train_blocks,
            "test_blocks": test_blocks,
            "label_horizon": label_horizon,
            "holdout_block": holdout,
            "out_of_sample_equity_tao_rao": report.out_of_sample_equity_tao_rao,
        },
        netuids=[],
        from_block=dataset.from_block,
        to_block=holdout - 1,
        initial_capital_rao=Decimal(0),
        order_size_rao=Decimal(0),
        execution_model=MODEL_VERSION,
    )
    session.add(run)
    session.flush()
    for fold in report.folds:
        session.add(
            BacktestValidationFold(
                run_id=run.id,
                fold_index=fold.index,
                train_start_block=fold.train_start,
                train_end_block=fold.train_end,
                test_start_block=fold.test_start,
                test_end_block=fold.test_end,
                parameters={
                    "ema_fast": fold.params["ema_fast"],
                    "ema_slow": fold.params["ema_slow"],
                    "return_bars": fold.params["return_bars"],
                    "purged_blocks": list(fold.purged_blocks),
                    "embargo_blocks": fold.embargo_blocks,
                    "source_version": fold.source_version,
                    "test_pnl_tao_rao": fold.test_pnl_tao_rao,
                },
            )
        )
    session.add(
        BacktestWarning(
            run_id=run.id,
            code="test_pnl_not_observed",
            detail="every test segment has no stored P&L, so out-of-sample equity stays empty",
        )
    )
    session.flush()
    return run


def _select(hypothesis: ResearchHypothesis):
    frozen = {
        "ema_fast": int(hypothesis.parameters["ema_fast"]),
        "ema_slow": int(hypothesis.parameters["ema_slow"]),
        "return_bars": int(hypothesis.parameters["return_bars"]),
    }

    def select(rows: tuple[Observation, ...]) -> dict[str, int]:
        if not rows:
            raise ConfigError("no training rows")
        return dict(frozen)

    return select


def _unobserved(rows: tuple[Observation, ...], params: dict[str, int]) -> None:
    del rows, params
    return None


def _key(
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    mode: str,
    train_blocks: int,
    test_blocks: int,
    label_horizon: int,
) -> str:
    payload = {
        "dataset": dataset.checksum,
        "hypothesis": hypothesis.name,
        "config_hash": hypothesis.config_hash,
        "mode": mode,
        "train_blocks": train_blocks,
        "test_blocks": test_blocks,
        "label_horizon": label_horizon,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
