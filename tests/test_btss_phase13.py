"""A pending outcome is not zero, and it does not change the decision that created it."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.strategy.contracts import SignalOutcome, StrategyDecision
from app.strategy.monitoring import MonitorSample, OutcomeLog, decision_after_outcome, report

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _sample(
    signal_id: str,
    lifecycle_id: int,
    outcome: SignalOutcome | None,
    *,
    quote: bool = False,
    available_at: datetime | None = None,
    state: str = "ACTIVE",
) -> MonitorSample:
    return MonitorSample(
        signal_id=signal_id,
        lifecycle_id=lifecycle_id,
        regime=None,
        state=state,
        as_of=WHEN,
        available_at=available_at,
        overlapping=True,
        quote_present=quote,
        stale=False,
        outcome=outcome,
    )


def _outcome(signal_id: str, gross: Decimal | None, pending: bool, version: str = "v1") -> SignalOutcome:
    return SignalOutcome(signal_id, "1h", version, gross, None, "partial", pending)


def test_pending_outcomes_stay_out_of_the_mean() -> None:
    pending = _outcome("a", None, True)
    closed = _outcome("b", Decimal(1), False)
    summary = report((_sample("a", 5, pending), _sample("b", 2, closed, available_at=WHEN + timedelta(seconds=60))))
    assert summary.mean_gross_return == Decimal(1)
    assert summary.pending_count == 1
    assert summary.missing_outcome_rate == Decimal("0.5")
    assert summary.portfolio_return is None
    assert summary.actual_fill_count is None
    assert summary.uncertainty is None
    assert summary.by_lifecycle == ((2, 1), (5, 1))
    assert summary.mean_latency_seconds == Decimal(60)
    only_pending = report((_sample("a", 5, pending, available_at=None),))
    assert only_pending.mean_gross_return is None
    assert only_pending.mean_latency_seconds is None
    unquoted = SignalOutcome("c", "1h", "v1", Decimal(1), Decimal("0.5"), "partial", False)
    assert report((_sample("c", 1, unquoted, quote=False),)).mean_net_return is None
    decision = StrategyDecision(action="BUY", reasons=("buy",), factors=(), blocked_reason=None)
    assert decision_after_outcome(decision, closed) is decision
    log = OutcomeLog()
    stored = log.add(closed)
    revised = log.revise(stored, "v2", Decimal(2), None)
    assert stored.gross_scenario_return == Decimal(1)
    assert revised.gross_scenario_return == Decimal(2)
    assert log.rows[0] is stored
