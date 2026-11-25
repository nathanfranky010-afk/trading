"""Copy the stored paper policy into the risk decision. Unset amounts stay unset."""

from __future__ import annotations

from decimal import Decimal

from app.risk.decision import POLICY_VERSION, Policy

FLAGS = (
    "enforce_reserve",
    "require_expiry",
    "require_quote",
    "require_regime",
    "require_correlation",
    "require_volatility",
    "require_drawdown",
)


def apply_policy(row, policy: Policy) -> None:
    """Write the policy fields the paper worker and the replay both store."""
    for name in FLAGS:
        setattr(row, name, getattr(policy, name))
    row.max_spot_age_blocks = policy.max_spot_age_blocks
    row.max_drawdown_rao = policy.max_drawdown_rao
    row.risk_budget = policy.risk_budget
    row.stop_distance = policy.stop_distance


def stored_policy(row) -> Policy:
    """The policy last saved for this row. A missing drawdown cap stays missing."""
    return Policy(
        version=getattr(row, "policy_version", POLICY_VERSION),
        enforce_reserve=bool(row.enforce_reserve),
        require_expiry=bool(row.require_expiry),
        require_quote=bool(row.require_quote),
        require_regime=bool(row.require_regime),
        require_correlation=bool(row.require_correlation),
        require_volatility=bool(row.require_volatility),
        require_drawdown=bool(row.require_drawdown),
        max_spot_age_blocks=int(row.max_spot_age_blocks),
        max_drawdown_rao=None if row.max_drawdown_rao is None else int(row.max_drawdown_rao),
        risk_budget=None if row.risk_budget is None else Decimal(row.risk_budget),
        stop_distance=None if row.stop_distance is None else Decimal(row.stop_distance),
    )
