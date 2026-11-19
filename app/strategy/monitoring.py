"""Performance counts. A pending return stays NULL, and overlapping signals are not a portfolio return."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.core.errors import ConfigError
from app.strategy.contracts import SignalOutcome, StrategyDecision


@dataclass(frozen=True)
class MonitorSample:
    signal_id: str
    lifecycle_id: int
    regime: str | None
    state: str
    as_of: datetime
    available_at: datetime | None
    overlapping: bool
    quote_present: bool
    stale: bool
    outcome: SignalOutcome | None


@dataclass(frozen=True)
class MonitorReport:
    signal_count: int
    invalidated_count: int
    pending_count: int
    closed_count: int
    stale_count: int
    missing_outcome_rate: Decimal | None
    mean_gross_return: Decimal | None
    mean_net_return: Decimal | None
    mean_latency_seconds: Decimal | None
    actual_fill_count: None
    portfolio_return: None
    uncertainty: None
    by_lifecycle: tuple[tuple[int, int], ...]


class OutcomeLog:
    """Append-only outcomes. A revision is a new version and does not edit the prior row."""

    def __init__(self) -> None:
        self.rows: tuple[SignalOutcome, ...] = ()

    def add(self, outcome: SignalOutcome) -> SignalOutcome:
        if outcome.pending and (outcome.gross_scenario_return is not None or outcome.net_scenario_return is not None):
            raise ConfigError("a pending outcome cannot store a return")
        for current in self.rows:
            if _same(current, outcome):
                return current
        self.rows = self.rows + (outcome,)
        return outcome

    def revise(
        self,
        prior: SignalOutcome,
        outcome_version: str,
        gross_scenario_return: Decimal | None,
        net_scenario_return: Decimal | None,
    ) -> SignalOutcome:
        if prior not in self.rows:
            raise ConfigError("a revision needs the stored outcome")
        return self.add(
            SignalOutcome(
                signal_id=prior.signal_id,
                horizon=prior.horizon,
                outcome_version=outcome_version,
                gross_scenario_return=gross_scenario_return,
                net_scenario_return=net_scenario_return,
                coverage=prior.coverage,
                pending=False,
            )
        )


def report(samples: tuple[MonitorSample, ...]) -> MonitorReport:
    gross = [sample.outcome.gross_scenario_return for sample in samples if _closed_gross(sample)]
    net = [sample.outcome.net_scenario_return for sample in samples if _closed_net(sample)]
    latency = [_latency(sample) for sample in samples if _latency(sample) is not None]
    pending = sum(1 for sample in samples if sample.outcome is None or sample.outcome.pending)
    counts: dict[int, int] = {}
    for sample in samples:
        counts[sample.lifecycle_id] = counts.get(sample.lifecycle_id, 0) + 1
    return MonitorReport(
        signal_count=len(samples),
        invalidated_count=sum(1 for sample in samples if sample.state == "INVALIDATED"),
        pending_count=pending,
        closed_count=len(gross),
        stale_count=sum(1 for sample in samples if sample.stale),
        missing_outcome_rate=None if not samples else Decimal(pending) / Decimal(len(samples)),
        mean_gross_return=_mean(gross),
        mean_net_return=_mean(net),
        mean_latency_seconds=_mean(latency),
        actual_fill_count=None,
        portfolio_return=None,
        uncertainty=None,
        by_lifecycle=tuple(sorted(counts.items())),
    )


def decision_after_outcome(decision: StrategyDecision, outcome: SignalOutcome) -> StrategyDecision:
    """The outcome is not an input. The original decision is returned unchanged."""
    del outcome
    return decision


def _closed_gross(sample: MonitorSample) -> bool:
    outcome = sample.outcome
    return outcome is not None and not outcome.pending and outcome.gross_scenario_return is not None


def _closed_net(sample: MonitorSample) -> bool:
    outcome = sample.outcome
    return (
        sample.quote_present
        and outcome is not None
        and not outcome.pending
        and outcome.net_scenario_return is not None
    )


def _latency(sample: MonitorSample) -> Decimal | None:
    if sample.available_at is None:
        return None
    return Decimal(int((sample.available_at - sample.as_of).total_seconds()))


def _mean(values: list[Decimal]) -> Decimal | None:
    if not values:
        return None
    return sum(values, Decimal(0)) / Decimal(len(values))


def _same(left: SignalOutcome, right: SignalOutcome) -> bool:
    return (left.signal_id, left.horizon, left.outcome_version) == (right.signal_id, right.horizon, right.outcome_version)
