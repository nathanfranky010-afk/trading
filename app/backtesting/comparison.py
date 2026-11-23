"""Compare ready rules on one dataset window. A missing return stays empty."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.compare import StrategyRun, compare
from app.backtesting.execution.runtime_quote import MODEL_VERSION
from app.core.errors import ConfigError
from app.database.models.btbs import ResearchComparison, ResearchDataset, ResearchHypothesis


def persist_comparison(
    session: Session,
    dataset: ResearchDataset,
    hypotheses: tuple[ResearchHypothesis, ...],
    *,
    initial_capital_rao: int,
    observed_at: datetime,
) -> ResearchComparison:
    """Align the ready rules. No return is filled in, and the result is not ranked."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if initial_capital_rao <= 0:
        raise ConfigError("capital")
    if len(hypotheses) < 2:
        raise ConfigError("a comparison needs two runs")
    names = tuple(row.name for row in hypotheses)
    if len(names) != len(set(names)):
        raise ConfigError("duplicate hypothesis")
    for row in hypotheses:
        if row.dataset_id != dataset.id:
            raise ConfigError("hypothesis dataset")
        if row.state != "ready":
            raise ConfigError("blocked hypothesis")
    regime = "regimes_absent" if int(dataset.coverage["regimes"]["rows"]) == 0 else "regime_present"
    runs = tuple(
        StrategyRun(
            row.name,
            row.strategy_version,
            dataset.from_block,
            dataset.to_block,
            dataset.checksum,
            (),
            initial_capital_rao,
            None,
            None,
            MODEL_VERSION,
            regime,
            None,
            None,
            {},
            None,
        )
        for row in hypotheses
    )
    report = compare(runs, evaluation="exploratory", config_hash=dataset.checksum)
    if report.ranked is not None:
        raise ConfigError("ranked")
    payload = {
        "dataset": dataset.checksum,
        "evaluation": report.evaluation,
        "names": list(report.names),
        "capital": initial_capital_rao,
        "execution_model": MODEL_VERSION,
        "from_block": dataset.from_block,
        "to_block": dataset.to_block,
        "fee_rate": None,
    }
    checksum = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    existing = session.scalar(select(ResearchComparison).where(ResearchComparison.checksum == checksum))
    if existing is not None:
        return existing
    stored = ResearchComparison(
        dataset_id=dataset.id,
        evaluation=report.evaluation,
        names=list(report.names),
        pairs=[
            {
                "left": pair.left,
                "right": pair.right,
                "return_diff": None if pair.return_diff is None else format(pair.return_diff, "f"),
                "difference_stderr": None if pair.difference_stderr is None else format(pair.difference_stderr, "f"),
            }
            for pair in report.pairs
        ],
        execution_model=MODEL_VERSION,
        from_block=dataset.from_block,
        to_block=dataset.to_block,
        initial_capital_rao=initial_capital_rao,
        fee_rate=None,
        checksum=checksum,
        compared_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(stored)
    session.flush()
    return stored
