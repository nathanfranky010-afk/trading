"""Copy the stored paper policy into the risk decision. Unset amounts stay unset."""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from app.analytics.liquidity import MODEL_VERSION as QUOTE_MODEL
from app.core.errors import ConfigError
from app.risk.capital import CAPITAL_VERSION, CapitalLimits
from app.risk.decision import POLICY_VERSION, Policy

PAPER_POLICY_VERSION = "btrs-paper-policy-v1"
# A worker with no stored percentage policy. Half of opening capital stays put,
# and one buy targets 2% of current equity.
CONSERVATIVE_LIMITS = CapitalLimits(
    reserve_fraction=Decimal("0.50"),
    purchase_fraction=Decimal("0.02"),
    max_subnet_share=Decimal("0.10"),
    max_total_share=Decimal("0.40"),
    max_correlated_share=Decimal("0.25"),
    max_pool_share=Decimal("0.01"),
    max_price_impact=Decimal("0.01"),
    max_drawdown_fraction=Decimal("0.15"),
    max_positions=8,
    allow_scale_in=False,
    valuation="spot",
)
CONSERVATIVE_RISK = Decimal("0.005")
CONSERVATIVE_STOP = Decimal("0.05")


@dataclass(frozen=True)
class PaperRiskLimits:
    """Defaults for a worker row that does not store its own cap."""

    max_open_positions: int = 3
    allow_scale_in: bool = False
    policy_version: str = PAPER_POLICY_VERSION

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
    row.capital_policy = policy.capital_document()


def with_conservative_capital(policy: Policy) -> Policy:
    """Size a buy from equity when the worker has no stored percentage policy."""
    if policy.capital is not None:
        return policy
    return replace(
        policy,
        capital=CONSERVATIVE_LIMITS,
        risk_budget=CONSERVATIVE_RISK if policy.risk_budget is None else policy.risk_budget,
        stop_distance=CONSERVATIVE_STOP if policy.stop_distance is None else policy.stop_distance,
    )


def service_policy(row, limits: PaperRiskLimits | None = None) -> Policy:
    """The paper service policy. A missing capital document uses the conservative limits."""
    return with_conservative_capital(stored_policy(row, limits))


def stored_policy(row, limits: PaperRiskLimits | None = None) -> Policy:
    """The policy last saved for this row, plus the paper position cap.

    A missing drawdown cap stays missing. A row that does not store
    max_open_positions uses the paper default, so a second buy of a lifecycle
    already held is position_limit unless allow_scale_in is set. A stored
    policy_version is kept. A worker row with no version uses the paper version.
    """
    document = getattr(row, "capital_policy", None)
    if document is not None:
        if not isinstance(document, dict) or document.get("algorithm") != CAPITAL_VERSION:
            raise ConfigError("unsupported paper capital policy")
        values = dict(document)
        del values["algorithm"]
        if values.pop("quote_model", None) != QUOTE_MODEL:
            raise ConfigError("unsupported paper capital quote model")
        try:
            del values["version"]  # Recompute and verify this digest; never trust the stored label alone.
            values["capital"] = CapitalLimits(**values["capital"])
            for name in ("risk_budget", "stop_distance", "max_subnet_share", "max_total_exposure",
                         "max_pool_share", "max_round_trip_impact", "max_exit_impact"):
                if values[name] is not None:
                    values[name] = Decimal(values[name])
            policy = Policy(**values)
        except (KeyError, TypeError, ArithmeticError) as exc:
            raise ConfigError("invalid stored paper capital policy") from exc
        if policy.capital_document() != document or getattr(row, "policy_version", policy.version) != policy.version:
            raise ConfigError("paper capital policy version mismatch")
        return policy
    chosen = limits or PaperRiskLimits()
    stored_cap = getattr(row, "max_open_positions", None)
    stored_scale = getattr(row, "allow_scale_in", None)
    version = getattr(row, "policy_version", None) or chosen.policy_version
    return Policy(
        version=version or POLICY_VERSION,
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
        max_open_positions=chosen.max_open_positions if stored_cap is None else int(stored_cap),
        allow_scale_in=chosen.allow_scale_in if stored_scale is None else bool(stored_scale),
    )
