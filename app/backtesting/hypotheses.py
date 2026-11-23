"""Bind the existing research rules to one accepted dataset. No signal is written."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import ResearchDataset, ResearchHypothesis
from app.strategy.baselines import BuyAndHold, HoldTao
from app.strategy.mean_reversion import MeanReversionStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.protocol import Strategy

ELIGIBILITY = "Open alpha_amm, finalized, fresh, and positive reserves."
EXECUTION = "runtime-quote-v1. A missing stored quote rejects. execution_enabled stays false."
RISK = "validation_status stays UNVALIDATED. A null expiry is refused by BTRS. r and d are unset."


@dataclass(frozen=True)
class Spec:
    strategy: Strategy
    hypothesis: str
    features: tuple[str, ...]
    parameters: dict[str, str]
    entry: str
    exit: str


def baselines() -> tuple[Spec, ...]:
    """The four rules already implemented. Each text describes that rule."""
    hold = HoldTao()
    buy = BuyAndHold()
    momentum = MomentumStrategy()
    reversion = MeanReversionStrategy()
    return (
        Spec(hold, "Hold TAO. This is a baseline.", (), {}, "HOLD.", "HOLD."),
        Spec(
            buy,
            "Buy an open Alpha AMM once and then hold. This is a baseline.",
            ("subnet_lifecycles",),
            {},
            "BUY when the lifecycle is an open alpha_amm and the account holds none of it.",
            "HOLD once that alpha is held.",
        ),
        Spec(
            momentum,
            "Fast EMA above the slow EMA, with a positive return, relative volume above the gate, and positive net flow.",
            ("market_candles", "capital_flows"),
            {
                "ema_fast": str(momentum.ema_fast),
                "ema_slow": str(momentum.ema_slow),
                "return_bars": str(momentum.return_bars),
                "volume_ratio_min": format(momentum.volume_ratio_min, "f"),
            },
            "BUY when the fast EMA is above the slow EMA, the return is positive, the volume ratio exceeds the gate, and net flow is positive.",
            "SELL when the fast EMA falls below the slow EMA while long, or when net flow is not positive while long.",
        ),
        Spec(
            reversion,
            "Buy a negative z-score while the stored regime is range_bound.",
            ("market_candles", "capital_flows", "market_regimes"),
            {
                "lookback": str(reversion.window),
                "entry_z": format(reversion.entry_z, "f"),
                "exit_z": format(reversion.exit_z, "f"),
                "invalidate_z": format(reversion.invalidate_z, "f"),
            },
            "BUY when z is at or below the entry and net flow is not negative.",
            "SELL when z is at or above the exit while long. z at or below the invalidate level blocks.",
        ),
    )


def bind(session: Session, dataset: ResearchDataset, bound_at: datetime) -> tuple[ResearchHypothesis, ...]:
    """Store the four baselines on an accepted dataset. A repeat returns the stored rows."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    stored: list[ResearchHypothesis] = []
    for spec in baselines():
        stored.append(_one(session, dataset, spec, bound_at))
    return tuple(stored)


def _one(session: Session, dataset: ResearchDataset, spec: Spec, bound_at: datetime) -> ResearchHypothesis:
    strategy = spec.strategy
    config_hash = strategy.validate_config({})
    existing = session.scalar(
        select(ResearchHypothesis).where(
            ResearchHypothesis.dataset_id == dataset.id,
            ResearchHypothesis.name == strategy.name,
        )
    )
    if existing is not None:
        return existing
    state, reason = _state(dataset, spec)
    row = ResearchHypothesis(
        dataset_id=dataset.id,
        name=strategy.name,
        strategy_version=strategy.version,
        config_hash=config_hash,
        hypothesis=spec.hypothesis,
        features=list(spec.features),
        parameters=spec.parameters,
        eligibility=ELIGIBILITY,
        entry=spec.entry,
        exit=spec.exit,
        risk=RISK,
        execution_assumption=EXECUTION,
        state=state,
        blocked_reason=reason,
        bound_at=bound_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _state(dataset: ResearchDataset, spec: Spec) -> tuple[str, str | None]:
    coverage = dataset.coverage
    name = spec.strategy.name
    if name == "mean_reversion" and int(coverage["regimes"]["rows"]) == 0:
        return "blocked", "regimes_absent"
    if name == "momentum":
        candles = int(coverage["candles"]["5m"]["buckets"])
        flows = int(coverage["flows"]["5m"]["rows"])
        if candles < int(getattr(spec.strategy, "lookback", 0)):
            return "blocked", "short_history"
        if flows == 0:
            return "blocked", "missing:net_flow"
    return "ready", None
