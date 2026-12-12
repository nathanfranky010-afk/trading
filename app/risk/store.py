"""Persist one risk decision. A repeated id returns the stored row and does not reserve cash again."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.btrs import RiskDecision, RiskPolicy, RiskViolation
from app.risk.decision import Decision, Policy, RiskRequest, decision_key, evaluate


class PolicyConflict(RuntimeError):
    """The stored policy version has different caps from the policy passed in."""


def record(session: Session, policy: Policy, request: RiskRequest, *, adjust_cash: bool = True) -> Decision:
    """Store once. Account-scoped requests already use their own ledger's available cash."""
    stored = stored_decision(session, decision_key(policy, request))
    if stored is not None:
        return stored
    policy_row = ensure_policy(session, policy)
    adjusted = request
    if request.paper_account_id is None:
        session.scalar(select(RiskPolicy).where(RiskPolicy.id == policy_row.id).with_for_update())
        if adjust_cash and request.action == "BUY" and request.cash_rao is not None:
            reserved = _reserved_rao(session, policy_row.id)
            adjusted = replace(request, cash_rao=request.cash_rao - reserved)
    decision = evaluate(policy, adjusted)
    try:
        with session.begin_nested():
            _insert(session, policy_row.id, request, decision)
            session.flush()
    except IntegrityError:
        stored = stored_decision(session, decision.decision_id)
        if stored is None:
            raise
        return stored
    return decision


def ensure_policy(session: Session, policy: Policy) -> RiskPolicy:
    """Retain each immutable version, including a saved paper policy that has not traded."""
    row = session.scalar(select(RiskPolicy).where(RiskPolicy.version == policy.version))
    if row is not None:
        _same(row, policy)
        return row
    row = RiskPolicy(
        version=policy.version,
        capital_policy=policy.capital_document(),
        enforce_reserve=policy.enforce_reserve,
        require_expiry=policy.require_expiry,
        require_quote=policy.require_quote,
        require_regime=policy.require_regime,
        require_correlation=policy.require_correlation,
        require_volatility=policy.require_volatility,
        require_drawdown=policy.require_drawdown,
        max_spot_age_blocks=policy.max_spot_age_blocks,
        max_drawdown_rao=policy.max_drawdown_rao,
        risk_budget=policy.risk_budget,
        stop_distance=policy.stop_distance,
        execution_enabled=False,
    )
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError:
        row = session.scalar(select(RiskPolicy).where(RiskPolicy.version == policy.version))
        if row is None:
            raise
        _same(row, policy)
    return row


def _same(row: RiskPolicy, policy: Policy) -> None:
    stored = (
        row.enforce_reserve,
        row.require_expiry,
        row.require_quote,
        row.require_regime,
        row.require_correlation,
        row.require_volatility,
        row.require_drawdown,
        row.max_spot_age_blocks,
        _whole(row.max_drawdown_rao),
        _ratio(row.risk_budget),
        _ratio(row.stop_distance),
    )
    incoming = (
        policy.enforce_reserve,
        policy.require_expiry,
        policy.require_quote,
        policy.require_regime,
        policy.require_correlation,
        policy.require_volatility,
        policy.require_drawdown,
        policy.max_spot_age_blocks,
        policy.max_drawdown_rao,
        _ratio(policy.risk_budget),
        _ratio(policy.stop_distance),
    )
    if stored != incoming or row.capital_policy != policy.capital_document():
        raise PolicyConflict(policy.version)


def _insert(session: Session, policy_id: int, request: RiskRequest, decision: Decision) -> None:
    row = RiskDecision(
        decision_id=decision.decision_id,
        paper_account_id=request.paper_account_id,
        policy_id=policy_id,
        signal_id=decision.signal_id,
        lifecycle_id=decision.lifecycle_id,
        netuid=decision.netuid,
        block_number=decision.block_number,
        action=request.action,
        verdict=decision.verdict,
        reason=decision.reason,
        reasons=list(decision.reasons),
        capital_inputs=decision.capital_inputs,
        requested_rao=decision.requested_rao,
        permitted_rao=decision.permitted_rao,
        cash_rao=request.cash_rao,
        evaluated_at=request.evaluated_at,
        execution_enabled=False,
    )
    session.add(row)
    session.flush()
    if decision.verdict == "REJECT":
        session.add(RiskViolation(decision_row_id=row.id, reason=decision.reason))


def _reserved_rao(session: Session, policy_id: int) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(RiskDecision.permitted_rao), 0)).where(
            RiskDecision.policy_id == policy_id,
            RiskDecision.paper_account_id.is_(None),
            RiskDecision.action == "BUY",
            RiskDecision.verdict.in_(("APPROVE", "REDUCE")),
        )
    )
    return int(total or 0)


def stored_decision(session: Session, decision_id: str) -> Decision | None:
    row = session.scalar(select(RiskDecision).where(RiskDecision.decision_id == decision_id))
    if row is None:
        return None
    return Decision(
        decision_id=row.decision_id,
        verdict=row.verdict,  # type: ignore[arg-type]
        reason=row.reason,
        reasons=tuple(row.reasons),
        permitted_rao=_whole(row.permitted_rao),
        requested_rao=_whole(row.requested_rao),
        policy_version=_version(session, row.policy_id),
        capital_inputs=row.capital_inputs,
        signal_id=row.signal_id,
        lifecycle_id=row.lifecycle_id,
        netuid=row.netuid,
        block_number=row.block_number,
        execution_enabled=False,
    )


def _version(session: Session, policy_id: int) -> str:
    version = session.scalar(select(RiskPolicy.version).where(RiskPolicy.id == policy_id))
    if version is None:
        raise PolicyConflict("missing")
    return version


def _whole(value: Decimal | int | None) -> int | None:
    if value is None:
        return None
    return int(value)


def _ratio(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)
