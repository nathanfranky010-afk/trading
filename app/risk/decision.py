"""In-memory risk decision. Nothing is signed, stored, or submitted."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from app.analytics.liquidity import MODEL_VERSION as QUOTE_MODEL
from app.backtesting.metrics import _volatility
from app.blockchain.runtimes import runtime_profile
from app.core.errors import ConfigError, RuntimeUnsupported
from app.database.models.base import RAO_PER_TAO
from app.risk.capital import CAPITAL_VERSION, CapitalLimits, CapitalPlan, decimal_text, ratio

POLICY_VERSION = "btrs-policy-v2"
SPECS = frozenset({491, 492, 493})
REGIME_LABELS = frozenset({"bullish", "bearish", "sideways", "high_volatility", "uncertain"})
MIN_CORRELATION_OBSERVATIONS = 30
MAX_SPOT_AGE_BLOCKS = 5
Verdict = Literal["APPROVE", "REDUCE", "REJECT"]


@dataclass(frozen=True)
class Policy:
    """Caps that have been approved. An unset budget does not default to a number."""

    version: str = POLICY_VERSION
    enforce_reserve: bool = True
    require_expiry: bool = True
    require_quote: bool = True
    require_regime: bool = True
    require_correlation: bool = True
    require_volatility: bool = True
    require_drawdown: bool = True
    max_spot_age_blocks: int = MAX_SPOT_AGE_BLOCKS
    max_drawdown_rao: int | None = None
    risk_budget: Decimal | None = None
    stop_distance: Decimal | None = None
    # btrs-policy-v3. None means the limit is not enforced for existing callers.
    max_open_positions: int | None = None
    max_subnet_share: Decimal | None = None
    max_total_exposure: Decimal | None = None
    min_cash_rao: int | None = None
    max_pool_share: Decimal | None = None
    max_round_trip_impact: Decimal | None = None
    max_exit_impact: Decimal | None = None
    allow_scale_in: bool = False
    capital: CapitalLimits | None = None

    def __post_init__(self) -> None:
        if self.capital is None:
            return
        if (self.risk_budget is None) != (self.stop_distance is None):
            raise ConfigError("risk budget and stop distance are set together")
        for name in ("risk_budget", "stop_distance"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, ratio(value, name))
        # These controls are intrinsic to percentage sizing, not optional UI gates.
        object.__setattr__(self, "require_quote", True)
        object.__setattr__(self, "require_drawdown", True)
        object.__setattr__(self, "max_open_positions", self.capital.max_positions)
        object.__setattr__(self, "allow_scale_in", self.capital.allow_scale_in)
        document = self.capital_document(include_version=False)
        encoded = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
        object.__setattr__(self, "version", f"{CAPITAL_VERSION}:{hashlib.sha256(encoded).hexdigest()}")

    def capital_document(self, *, include_version: bool = True) -> dict | None:
        if self.capital is None:
            return None
        result = {"algorithm": CAPITAL_VERSION, "quote_model": QUOTE_MODEL, "capital": self.capital.document()}
        if include_version:
            result["version"] = self.version
        for field in fields(self):
            if field.name not in {"version", "capital"}:
                value = getattr(self, field.name)
                result[field.name] = decimal_text(value) if isinstance(value, Decimal) else value
        return result


@dataclass(frozen=True)
class RiskRequest:
    signal_id: str | None
    signal_block: int | None
    expires_at: datetime | None
    evaluated_at: datetime
    strategy: str
    strategy_version: str
    lifecycle_id: int
    netuid: int
    block_number: int
    spec_version: int | None
    action: str
    requested_rao: int | None
    equity_rao: int | None
    cash_rao: int | None
    held_alpha_rao: int | None
    spot_rao: int | None
    reserve_tao_rao: int | None
    quote_size_rao: int | None
    quote_output_rao: int | None
    quote_slippage_rao: int | None = None
    spot_block: int | None = None
    peak_equity_rao: int | None = None
    regime: str | None = None
    correlation: Decimal | None = None
    correlation_observations: int | None = None
    returns: tuple[Decimal, ...] | None = None
    returns_provider: Callable[[], tuple[Decimal, ...] | None] | None = None
    whale_count: int | None = None
    execution_enabled: bool = False
    open_positions: int | None = None
    lifecycle_already_open: bool = False
    subnet_share: Decimal | None = None
    total_exposure_share: Decimal | None = None
    pool_share: Decimal | None = None
    round_trip_impact: Decimal | None = None
    exit_impact: Decimal | None = None
    exit_quote_missing: bool = False
    reserve_multiple_breach: bool = False
    cash_after_rao: int | None = None
    paper_account_id: int | None = None
    capital_plan: CapitalPlan | None = None
    paper_execution_block: int | None = None


@dataclass(frozen=True)
class Decision:
    decision_id: str
    verdict: Verdict
    reason: str
    reasons: tuple[str, ...]
    permitted_rao: int | None
    requested_rao: int | None
    policy_version: str
    signal_id: str | None
    lifecycle_id: int
    netuid: int
    block_number: int
    execution_enabled: bool
    capital_inputs: dict | None = None


def exit_alpha_rao(
    action: str,
    requested_tao_rao: int | None,
    held_alpha_rao: int | None,
    price_rao: int | None = None,
) -> int | None:
    """Alpha rao an exit sends.

    ``requested_tao_rao`` is the paper order size in TAO rao. It is not an
    alpha amount. A SELL sends every held alpha rao, so the position reaches
    zero. A REDUCE converts that TAO rao into alpha rao at ``price_rao``
    (TAO rao per 1 alpha, which is 1e9 alpha-rao) and caps the result at the
    held alpha. An exit quote takes alpha as input, so its size is chosen
    from the stored spot before the quote is fetched. A missing spot,
    a non-positive input, or a conversion that rounds to zero alpha rao
    returns None.
    """
    if action not in {"SELL", "REDUCE"}:
        return None
    if held_alpha_rao is None or int(held_alpha_rao) <= 0:
        return None
    held = int(held_alpha_rao)
    if action == "SELL":
        return held
    if requested_tao_rao is None or int(requested_tao_rao) <= 0:
        return None
    if price_rao is None or int(price_rao) <= 0:
        return None
    alpha_rao = (int(requested_tao_rao) * RAO_PER_TAO) // int(price_rao)
    if alpha_rao <= 0:
        return None
    return min(alpha_rao, held)


def evaluate(policy: Policy, request: RiskRequest) -> Decision:
    """Return APPROVE, REDUCE, or REJECT. `execution_enabled` on the result is false."""
    reason = _reason(policy, request)
    permitted = None if reason is not None else request.requested_rao
    if reason is None and request.action in {"SELL", "REDUCE"}:
        permitted = exit_alpha_rao(request.action, request.requested_rao, request.held_alpha_rao, request.spot_rao)
    verdict: Verdict = "REJECT" if reason is not None else "APPROVE"
    if reason is None and request.action == "BUY" and policy.capital is not None:
        plan = request.capital_plan
        assert plan is not None and plan.size_rao is not None and plan.target_rao is not None
        permitted = plan.size_rao
        if permitted < plan.target_rao:
            verdict, reason = "REDUCE", plan.binding
    elif reason is None and request.action == "BUY":
        budget = _budget_rao(request.equity_rao, policy)
        assert budget is not None and request.requested_rao is not None
        permitted = min(request.requested_rao, budget)
        binding = "risk_budget"
        if request.quote_size_rao is not None and request.quote_size_rao < permitted:
            permitted = request.quote_size_rao
            binding = "quote_capacity"
        if permitted <= 0:
            verdict, reason, permitted = "REJECT", "zero_size", None
        elif (policy.require_quote or request.paper_execution_block is not None) and request.quote_size_rao != permitted:
            verdict, reason, permitted = "REJECT", "quote_mismatch", None
        elif permitted < request.requested_rao:
            verdict, reason = "REDUCE", binding
    return _decision(policy, request, verdict, reason or "approved", permitted)


def _reason(policy: Policy, request: RiskRequest) -> str | None:
    if request.execution_enabled:
        return "execution_disabled"
    if request.action not in {"BUY", "SELL", "REDUCE"}:
        return "unsupported_action"
    if not request.signal_id:
        return "missing_signal"
    if not _runtime_known(request.spec_version):
        return "unsupported_spec"
    if request.signal_block is None:
        return "missing_signal_block"
    if request.paper_execution_block is not None:
        if (request.paper_account_id is None or request.paper_execution_block != request.block_number
                or request.signal_block >= request.block_number):
            return "signal_off_block"
    elif request.signal_block != request.block_number:
        return "signal_off_block"
    if policy.require_expiry and request.expires_at is None:
        return "missing_expiry"
    if request.expires_at is not None and request.evaluated_at >= request.expires_at:
        return "stale"
    if policy.capital is not None and request.action == "BUY":
        plan = request.capital_plan
        if request.paper_account_id is None or plan is None:
            return "missing_paper_capital"
        if plan.reason is not None:
            return plan.reason
        if (plan.size_rao is None or plan.target_rao is None or not 0 < plan.size_rao <= plan.target_rao
                or plan.target_rao != request.requested_rao):
            return "invalid_capital_size"
        if request.cash_rao is None:
            return "missing_cash"
        if request.cash_rao - plan.size_rao <= plan.inputs["protected_floor_rao"]:
            return "protected_reserve"
        if request.quote_size_rao != plan.size_rao:
            return "quote_mismatch"
        if (policy.max_round_trip_impact is not None and request.round_trip_impact is None
                or policy.max_exit_impact is not None and request.exit_impact is None):
            return "missing_impact"
        return _quote_reason(policy, request, plan.size_rao) or _market_reason(policy, request) or _research_limits(policy, request)
    if request.requested_rao is None or request.requested_rao <= 0:
        return "missing_size"
    if request.action in {"SELL", "REDUCE"}:
        return _exit_reason(policy, request)
    return _buy_reason(policy, request)


def _exit_reason(policy: Policy, request: RiskRequest) -> str | None:
    if request.spot_rao is None:
        return "missing_mark"
    if request.held_alpha_rao is None:
        return "missing_position"
    size = exit_alpha_rao(request.action, request.requested_rao, request.held_alpha_rao, request.spot_rao)
    if size is None:
        return "insufficient_alpha"
    return _quote_reason(policy, request, size)


def _buy_reason(policy: Policy, request: RiskRequest) -> str | None:
    if request.equity_rao is None or request.equity_rao <= 0:
        return "missing_equity"
    if request.cash_rao is None:
        return "missing_cash"
    assert request.requested_rao is not None
    if request.requested_rao > request.cash_rao:
        return "insufficient_tao"
    if policy.enforce_reserve:
        if request.reserve_tao_rao is None:
            return "missing_liquidity"
        if request.requested_rao > request.reserve_tao_rao:
            return "insufficient_liquidity"
    quote = _quote_reason(policy, request, request.requested_rao)
    if quote is not None:
        return quote
    market = _market_reason(policy, request)
    if market is not None:
        return market
    budget = _budget_rao(request.equity_rao, policy)
    if budget is None:
        return "risk_budget_not_configured"
    if budget <= 0:
        return "zero_size"
    return _research_limits(policy, request)


def _research_limits(policy: Policy, request: RiskRequest) -> str | None:
    """Caps added for research replay. An unset cap does not change an existing caller."""
    if request.reserve_multiple_breach:
        return "reserve_multiple"
    if policy.max_pool_share is not None:
        if request.pool_share is None:
            return "missing_exposure"
        if request.pool_share > policy.max_pool_share:
            return "depth_cap"
    if policy.max_round_trip_impact is not None and request.round_trip_impact is not None:
        if request.round_trip_impact > policy.max_round_trip_impact:
            return "impact_cap"
    if request.exit_quote_missing and policy.max_exit_impact is not None:
        return "missing_exit_quote"
    if policy.max_exit_impact is not None and request.exit_impact is not None:
        if request.exit_impact > policy.max_exit_impact:
            return "exit_impact_cap"
    if policy.capital is None and policy.max_open_positions is not None and request.action not in {"SELL", "REDUCE"}:
        if request.open_positions is None:
            return "missing_exposure"
        if request.open_positions >= policy.max_open_positions or (
            request.lifecycle_already_open and not policy.allow_scale_in
        ):
            return "position_limit"
    if policy.max_subnet_share is not None:
        if request.subnet_share is None:
            return "missing_exposure"
        if request.subnet_share > policy.max_subnet_share:
            return "subnet_cap"
    if policy.max_total_exposure is not None:
        if request.total_exposure_share is None:
            return "missing_exposure"
        if request.total_exposure_share > policy.max_total_exposure:
            return "exposure_cap"
    if policy.min_cash_rao is not None:
        if request.cash_after_rao is None:
            return "missing_exposure"
        if request.cash_after_rao < policy.min_cash_rao:
            return "cash_reserve"
    return None


def _quote_reason(policy: Policy, request: RiskRequest, size_rao: int) -> str | None:
    if not policy.require_quote and request.paper_execution_block is None:
        return None
    if request.quote_size_rao is None or request.quote_output_rao is None:
        return "no_quote"
    if request.quote_output_rao <= 0:
        return "insufficient_liquidity"
    if request.quote_slippage_rao is None:
        return "missing_impact"
    if request.quote_slippage_rao < 0:
        return "invalid_quote"
    if request.quote_size_rao != size_rao and request.action != "BUY":
        return "quote_mismatch"
    return None


def _market_reason(policy: Policy, request: RiskRequest) -> str | None:
    """Reject a buy when a required stored observation is missing. No label or coefficient is invented."""
    if request.spot_rao is None or request.spot_block is None:
        return "missing_mark"
    age = request.block_number - request.spot_block
    if age < 0 or age > policy.max_spot_age_blocks:
        return "stale_mark"
    if policy.require_drawdown:
        if request.peak_equity_rao is None or request.equity_rao is None:
            return "missing_mark"
        if request.equity_rao > request.peak_equity_rao:
            return "missing_mark"
        drawdown = request.peak_equity_rao - request.equity_rao
        if policy.max_drawdown_rao is not None and drawdown >= policy.max_drawdown_rao:
            return "drawdown_halt"
    if policy.require_regime and request.regime not in REGIME_LABELS:
        return "missing_regime"
    if policy.require_correlation:
        if request.correlation is None or request.correlation_observations is None:
            return "missing_correlation"
        if request.correlation_observations < MIN_CORRELATION_OBSERVATIONS or abs(request.correlation) > 1:
            return "missing_correlation"
    if policy.require_volatility:
        returns = _resolved_returns(request)
        if returns is None or any(value is None for value in returns):
            return "missing_volatility"
        if _volatility(returns) is None:
            return "missing_volatility"
    return None


def _resolved_returns(request: RiskRequest) -> tuple[Decimal, ...] | None:
    """Use the supplied series. Load one only after quote, regime, and correlation have passed."""
    if request.returns is not None:
        return request.returns
    if request.returns_provider is None:
        return None
    return request.returns_provider()


def _runtime_known(spec_version: int | None) -> bool:
    """A spec is usable when a profile was registered. A higher number alone is not enough."""
    if spec_version is None:
        return False
    try:
        runtime_profile(spec_version)
    except RuntimeUnsupported:
        return False
    return True


def _budget_rao(equity_rao: int | None, policy: Policy) -> int | None:
    """Floor of `equity * r / d` in rao. An unset r or d stays unset."""
    if equity_rao is None or policy.risk_budget is None or policy.stop_distance is None:
        return None
    risk, stop = Decimal(policy.risk_budget), Decimal(policy.stop_distance)
    if not risk.is_finite() or not stop.is_finite() or risk <= 0 or stop <= 0:
        return None
    return int(equity_rao * Fraction(risk) / Fraction(stop))


def decision_key(policy: Policy, request: RiskRequest) -> str:
    """Identify a retry independently of the balance, verdict, or evaluation time."""
    payload = {
        "action": request.action,
        "block": request.block_number,
        "lifecycle_id": request.lifecycle_id,
        "policy": policy.version,
        "requested_rao": request.requested_rao,
        "signal_id": request.signal_id,
    }
    if request.paper_account_id is not None:
        payload["paper_account_id"] = request.paper_account_id
    if policy.capital is not None and request.action == "BUY":
        # The book and therefore its purchase target can change after the first fill.
        del payload["requested_rao"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _decision(policy: Policy, request: RiskRequest, verdict: Verdict, reason: str, permitted: int | None) -> Decision:
    reasons = [reason]
    if verdict != "REJECT":
        if request.whale_count is None:
            reasons.append("whale_not_evaluated")
        elif request.whale_count > 0:
            reasons.append("whale_observed")
    return Decision(
        decision_id=decision_key(policy, request),
        verdict=verdict,
        reason=reason,
        reasons=tuple(reasons),
        permitted_rao=permitted,
        requested_rao=request.requested_rao,
        policy_version=policy.version,
        signal_id=request.signal_id,
        lifecycle_id=request.lifecycle_id,
        netuid=request.netuid,
        block_number=request.block_number,
        execution_enabled=False,
        capital_inputs=None if request.capital_plan is None else request.capital_plan.inputs,
    )
