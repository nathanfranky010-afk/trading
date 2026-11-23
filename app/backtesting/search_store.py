"""Persist a training-only parameter search. The holdout is not scored."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import MODEL_VERSION
from app.backtesting.optimize import Axis, Row, TrainView, search
from app.backtesting.warehouse import QUOTE_MODEL
from app.core.errors import ConfigError
from app.database.models import LiquidityEstimate
from app.database.models.btbs import BacktestOptimizationTrial, BacktestRun, BacktestWarning, ResearchDataset, ResearchHypothesis
from app.strategy.momentum import MomentumStrategy

STATEMENT = (
    "Training-window parameter search. The score counts bars after warm-up. "
    "Not an out-of-sample result and not a performance claim. execution_enabled is false."
)
FIDELITY = "unverified-warehouse"


def persist_search(
    session: Session,
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    *,
    train_end: int,
    axes: tuple[Axis, ...],
    method: str,
    budget: int,
    seed: int,
    observed_at: datetime,
) -> BacktestRun:
    """Search momentum lengths on blocks at or before `train_end`. A repeat returns the stored run."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if hypothesis.dataset_id != dataset.id:
        raise ConfigError("hypothesis dataset")
    if hypothesis.state != "ready" or hypothesis.name != "momentum":
        raise ConfigError("blocked hypothesis")
    if not dataset.from_block <= train_end < dataset.to_block:
        raise ConfigError("train_end")
    if dataset.coverage["blocks"]["gap"] != 0:
        raise ConfigError("range_not_stored")
    if tuple(axis.name for axis in axes) != ("ema_fast", "ema_slow"):
        raise ConfigError("search axis")
    key = _key(dataset, hypothesis, train_end, axes, method, budget, seed)
    existing = session.scalar(select(BacktestRun).where(BacktestRun.run_key == key))
    if existing is not None:
        return existing
    rows = tuple(Row(block, 0) for block in range(dataset.from_block, dataset.to_block + 1))
    view = TrainView(rows, train_end)
    result = search(view, axes, _objective(hypothesis, train_end), method=method, budget=budget, seed=seed)
    fee = _training_fee(session, dataset.from_block, train_end)
    run = BacktestRun(
        status="completed",
        fidelity_label=FIDELITY,
        started_at=observed_at,
        completed_at=observed_at,
        config_hash=hypothesis.config_hash,
        seed=seed,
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
            "method": method,
            "budget": budget,
            "seed": seed,
            "train_end": train_end,
            "holdout_block": dataset.to_block,
            "selected_index": result.selected_index,
            "axes": [{"name": axis.name, "low": axis.low, "high": axis.high, "step": axis.step} for axis in axes],
        },
        netuids=[],
        from_block=dataset.from_block,
        to_block=train_end,
        initial_capital_rao=Decimal(0),
        order_size_rao=Decimal(0),
        execution_model=MODEL_VERSION,
    )
    session.add(run)
    session.flush()
    for trial in result.trials:
        session.add(_trial(run.id, trial, fee))
    session.add(BacktestWarning(run_id=run.id, code="training_window", detail=result.warning))
    if result.trial_count > 1:
        session.add(
            BacktestWarning(
                run_id=run.id,
                code="multiple_testing",
                detail="the search compared more than one parameter set on the same training window",
            )
        )
    session.flush()
    return run


def _objective(hypothesis: ResearchHypothesis, train_end: int):
    def score(view: TrainView, params: dict[str, int]) -> Decimal | None:
        if any(row.block > train_end for row in view.rows()):
            raise ConfigError("training window")
        strategy = MomentumStrategy()
        strategy.validate_config(
            {
                "ema_fast": params["ema_fast"],
                "ema_slow": params["ema_slow"],
                "return_bars": int(hypothesis.parameters["return_bars"]),
                "volume_ratio_min": hypothesis.parameters["volume_ratio_min"],
            }
        )
        count = len(view.rows())
        if count < strategy.lookback:
            return None
        return Decimal(count - strategy.lookback)

    return score


def _training_fee(session: Session, from_block: int, train_end: int) -> int | None:
    bounds = (
        LiquidityEstimate.block_number.between(from_block, train_end),
        LiquidityEstimate.model_version == QUOTE_MODEL,
    )
    missing = session.scalar(
        select(func.count()).select_from(LiquidityEstimate).where(*bounds, LiquidityEstimate.fee_rao.is_(None))
    )
    if missing:
        return None
    total = session.scalar(select(func.sum(LiquidityEstimate.fee_rao)).where(*bounds))
    return None if total is None else int(total)


def _trial(run_id: int, trial, fee: int | None) -> BacktestOptimizationTrial:
    payload = {
        "params": trial.params,
        "score": None if trial.score is None else format(trial.score, "f"),
        "status": trial.status,
        "reason": trial.reason,
        "training_fee_rao": fee,
        "holdout_score": None,
    }
    return BacktestOptimizationTrial(
        run_id=run_id,
        trial_index=trial.index,
        config_hash=_digest(trial.params),
        outcome=payload,
        failed=trial.status != "completed",
    )


def _key(
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    train_end: int,
    axes: tuple[Axis, ...],
    method: str,
    budget: int,
    seed: int,
) -> str:
    payload = {
        "dataset": dataset.checksum,
        "hypothesis": hypothesis.name,
        "config_hash": hypothesis.config_hash,
        "train_end": train_end,
        "method": method,
        "budget": budget,
        "seed": seed,
        "axes": [[axis.name, axis.low, axis.high, axis.step] for axis in axes],
    }
    return _digest(payload)


def _digest(payload: object) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

