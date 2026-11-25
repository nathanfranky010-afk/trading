"""Learning readiness and bounded search settings. The fit stays refused. Objective coefficients stay unset."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.optimize import Axis, Row, SearchResult, TrainView, search
from app.core.errors import ConfigError
from app.database.models import SubnetAnalysisSnapshot, SubnetPoolSnapshot, TradingFeature
from app.database.models.btss import OptimizationExperiment, StrategyVersion
from app.strategy.configuration import insert_version, load_version
from app.strategy.ml import GATE_FAILURES, fit_baseline
from app.strategy.schema import definition, normalize

CANDIDATE_HYPOTHESIS = "Parameter candidate from a bounded search. The training score is not an out-of-sample result."


def learning_report(session: Session) -> dict[str, object]:
    """Report the closed gate and what is actually stored. Nothing here is marked ready for training."""
    try:
        fit_baseline((), "unavailable")
    except ConfigError as exc:
        refusal = str(exc)
    else:
        refusal = None
    spot = session.scalars(
        select(SubnetPoolSnapshot.spot_price_rao).where(SubnetPoolSnapshot.spot_price_rao.is_not(None)).limit(1)
    ).first()
    feature = session.scalars(select(TradingFeature.lifecycle_id).limit(1)).first()
    tao_usd = session.scalars(
        select(SubnetAnalysisSnapshot.tao_usd).where(SubnetAnalysisSnapshot.tao_usd.is_not(None)).limit(1)
    ).first()
    return {
        "ready": False,
        "fit_refused": refusal is not None,
        "fit_message": refusal,
        "gate_names": list(GATE_FAILURES),
        "observed_span_208_blocks": "unmeasured",
        "spot_price_observed": spot is not None,
        "trading_feature_observed": feature is not None,
        "tao_usd_observed": tao_usd is not None,
        "outcome_horizon": None,
        "execution_enabled": False,
    }


def validate_search(
    name: str,
    parent: dict[str, object],
    axes: tuple[Axis, ...],
    locked: frozenset[str],
    *,
    method: str,
    budget: int,
    seed: int,
    objective: str | None,
) -> dict[str, object]:
    """Check a search against the field catalog. An objective coefficient is refused."""
    if objective is not None:
        raise ConfigError("objective")
    if method not in {"grid", "random"}:
        raise ConfigError("method")
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1:
        raise ConfigError("budget")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ConfigError("seed")
    item = definition(name)
    eligible = {field.key for field in item.fields if field.optimization_eligible}
    known = {field.key for field in item.fields}
    if not locked <= known:
        raise ConfigError("locked")
    searched = {axis.name for axis in axes}
    if not searched <= eligible or searched & locked:
        raise ConfigError("search field")
    if any(axis.step < 1 or axis.low > axis.high or isinstance(axis.low, bool) for axis in axes):
        raise ConfigError("bounds")
    values = dict(parent)
    for axis in axes:
        values[axis.name] = axis.low
    low = normalize(name, values)
    for axis in axes:
        values[axis.name] = axis.high
    high = normalize(name, values)
    return {
        "name": name,
        "method": method,
        "budget": budget,
        "seed": seed,
        "locked": sorted(locked),
        "axes": [{"name": axis.name, "low": axis.low, "high": axis.high, "step": axis.step} for axis in axes],
        "low_canonical": low.canonical,
        "high_canonical": high.canonical,
        "objective": None,
        "execution_enabled": False,
    }


def start_experiment(
    session: Session,
    name: str,
    parent_version_id: int,
    axes: tuple[Axis, ...],
    locked: frozenset[str],
    *,
    method: str,
    budget: int,
    seed: int,
    created_at: datetime,
) -> OptimizationExperiment:
    """Record a search that the data gate blocks. This does not fit a model or read market rows into a search."""
    parent = session.get(StrategyVersion, parent_version_id)
    if parent is None or parent.strategy_id != name:
        raise ConfigError("version")
    stored = load_version(session, parent_version_id)
    if stored is None:
        raise ConfigError("version")
    checked = validate_search(
        name,
        stored.normalized.parameters,
        axes,
        locked,
        method=method,
        budget=budget,
        seed=seed,
        objective=None,
    )
    report = learning_report(session)
    row = OptimizationExperiment(
        strategy_id=name,
        parent_version_id=parent_version_id,
        method=method,
        seed=seed,
        budget=budget,
        status="blocked",
        objective=None,
        search_text=json.dumps(
            {"axes": checked["axes"], "locked": checked["locked"]},
            sort_keys=True,
            separators=(",", ":"),
        ),
        failure=str(report["fit_message"]),
        created_at=created_at,
    )
    session.add(row)
    session.flush()
    return row


def cancel_experiment(session: Session, experiment_id: int) -> OptimizationExperiment:
    row = session.get(OptimizationExperiment, experiment_id)
    if row is None:
        raise ConfigError("experiment")
    if row.status != "completed":
        row.status = "cancelled"
        session.flush()
    return row


def isolated_search(*, seed: int, budget: int) -> SearchResult:
    """Score an in-memory training window. The holdout has no reader. The score is a row count."""
    rows = tuple(Row(block, block) for block in range(1, 5))
    view = TrainView(rows, train_end=3)
    axes = (Axis("length", 1, 2, 1),)

    def objective(train: TrainView, params: dict[str, int]) -> Decimal | None:
        if params["length"] < 1:
            return None
        return Decimal(len(train.rows()))

    return search(view, axes, objective, method="grid", budget=budget, seed=seed)


def record_candidate(
    session: Session,
    parent_version_id: int,
    raw: dict[str, object],
    *,
    saved_at: datetime,
) -> StrategyVersion:
    """Insert an unvalidated optimizer version. The parent row and the research selection stay as they are."""
    parent = load_version(session, parent_version_id)
    if parent is None:
        raise ConfigError("version")
    labels = session.scalars(select(StrategyVersion.version).where(StrategyVersion.strategy_id == parent.normalized.name)).all()
    numbers = [int(label) for label in labels if str(label).isdigit()]
    label = str(max(numbers) + 1 if numbers else 0)
    return insert_version(
        session,
        parent.normalized.name,
        raw,
        hypothesis=CANDIDATE_HYPOTHESIS,
        origin="OPTIMIZER",
        saved_at=saved_at,
        parent_version_id=parent.version_id,
        version_label=label,
    )
