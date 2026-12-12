"""Paper percentage sizing. Monetary quantities are whole rao; limits are exact fractions."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import floor

from app.core.errors import ConfigError

CAPITAL_VERSION = "paper-capital-v1"
CAPITAL_RATIOS = (
    "reserve_fraction", "purchase_fraction", "max_subnet_share", "max_total_share",
    "max_correlated_share", "max_pool_share", "max_price_impact", "max_drawdown_fraction",
)


def ratio(value, name: str, *, zero: bool = False) -> Decimal:
    if not isinstance(value, (str, Decimal, int)) or isinstance(value, bool):
        raise ConfigError(f"{name}: enter a decimal fraction")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ConfigError(f"{name}: enter a decimal fraction") from None
    if not number.is_finite() or not 0 <= number <= 1 or (not zero and number == 0):
        bound = "[0, 1]" if zero else "(0, 1]"
        raise ConfigError(f"{name}: fraction must be in {bound}")
    if number.as_tuple().exponent < -18:
        raise ConfigError(f"{name}: at most 18 decimal places")
    return number if number else Decimal(0)


def decimal_text(value: Decimal) -> str:
    whole, _, fraction = format(value, "f").partition(".")
    return (whole + "." + fraction.rstrip("0")).rstrip(".")


@dataclass(frozen=True)
class CapitalLimits:
    reserve_fraction: Decimal
    purchase_fraction: Decimal
    max_subnet_share: Decimal
    max_total_share: Decimal
    max_correlated_share: Decimal
    max_pool_share: Decimal
    max_price_impact: Decimal
    max_drawdown_fraction: Decimal
    max_positions: int
    allow_scale_in: bool
    valuation: str

    def __post_init__(self) -> None:
        for name in CAPITAL_RATIOS:
            value = ratio(getattr(self, name), name, zero=name in {"reserve_fraction", "max_price_impact"})
            object.__setattr__(self, name, value)
        if type(self.max_positions) is not int or self.max_positions < 1:
            raise ConfigError("max_positions: enter a positive integer")
        if type(self.allow_scale_in) is not bool:
            raise ConfigError("allow_scale_in: expected a boolean")
        if self.valuation not in {"spot", "net_liquidation"}:
            raise ConfigError("valuation: choose spot or net_liquidation")

    def document(self) -> dict:
        return {
            **{name: decimal_text(getattr(self, name)) for name in CAPITAL_RATIOS},
            "valuation": self.valuation,
            "max_positions": self.max_positions,
            "allow_scale_in": self.allow_scale_in,
        }


@dataclass(frozen=True)
class CapitalPlan:
    """The target, then the actual admissible quote size; a refusal has no size."""

    target_rao: int | None
    size_rao: int | None
    reason: str | None
    binding: str | None
    inputs: dict


def purchase_plan(
    limits: CapitalLimits, *, initial_rao: int, cash_rao: int, reserved_rao: int,
    values: dict[int, int | None], pending: dict[int, int], correlations: dict[int, Decimal | None],
    lifecycle_id: int, pool_rao: int | None, peak_rao: int | None, risk: Decimal | None, stop: Decimal | None,
) -> CapitalPlan:
    """Cap gross debit before seeking a quote. Equality at the protected floor rejects."""
    available = cash_rao - reserved_rao
    reserve = initial_rao * Fraction(limits.reserve_fraction)
    equity = None if None in values.values() else cash_rao + sum(values.values())
    target = None if equity is None else int(equity * Fraction(limits.purchase_fraction))
    evidence = {
        "valuation": limits.valuation, "initial_rao": initial_rao, "cash_rao": cash_rao,
        "reserved_rao": reserved_rao, "available_rao": available, "equity_rao": equity,
        "peak_rao": peak_rao, "protected_floor_rao": reserve.numerator // reserve.denominator,
        "minimum_cash_after_rao": reserve.numerator // reserve.denominator + 1,
        "target_rao": target, "pool_reserve_rao": pool_rao,
        "values_rao": {str(k): v for k, v in values.items()},
        "pending_buys_rao": {str(k): v for k, v in pending.items()},
        "correlations": {str(k): None if v is None else decimal_text(v) for k, v in correlations.items()},
        "risk_fraction": None if risk is None else decimal_text(risk),
        "stop_fraction": None if stop is None else decimal_text(stop),
    }

    def refuse(reason: str) -> CapitalPlan:
        return CapitalPlan(target, None, reason, None, evidence)

    if equity is None or equity <= 0:
        return refuse("missing_equity")
    if available <= reserve:
        return refuse("protected_reserve")
    if sum(pending.values()) != reserved_rao:
        return refuse("unattributed_reservation")
    if risk is None or stop is None:
        return refuse("risk_budget_not_configured")
    if peak_rao is None:
        return refuse("missing_mark")
    if peak_rao - equity >= peak_rao * Fraction(limits.max_drawdown_fraction):
        return refuse("drawdown_halt")
    if pool_rao is None or pool_rao <= 0:
        return refuse("missing_liquidity")
    exposed = set(values) | set(pending)
    if lifecycle_id in exposed:
        if not limits.allow_scale_in:
            return refuse("position_limit")
    elif len(exposed) >= limits.max_positions:
        return refuse("position_limit")
    exposures = {k: values.get(k, 0) + pending.get(k, 0) for k in exposed}
    subnet = exposures.get(lifecycle_id, 0)
    correlated = Fraction(subnet)
    for peer in exposed - {lifecycle_id}:
        coefficient = correlations.get(peer)
        if coefficient is None or not coefficient.is_finite() or not -1 <= coefficient <= 1:
            return refuse("missing_portfolio_correlation")
        # A negative estimate is not spare capacity. A positive one consumes budget.
        correlated += exposures[peer] * max(0, Fraction(coefficient))
    budget = equity * Fraction(risk)
    assert target is not None
    caps = {
        "purchase_allocation": target,
        "risk_budget": int(budget / Fraction(stop)),
        "depth_cap": int(pool_rao * Fraction(limits.max_pool_share)),
        "subnet_cap": int(equity * Fraction(limits.max_subnet_share)) - subnet,
        "exposure_cap": int(equity * Fraction(limits.max_total_share)) - sum(exposures.values()),
        "correlated_cap": floor(equity * Fraction(limits.max_correlated_share) - correlated),
        "protected_reserve": floor(available - reserve),
    }
    evidence.update(risk_budget_rao=int(budget), caps_rao=caps)
    binding = min(caps, key=caps.get)
    size = caps[binding]
    if available - size <= reserve:
        return refuse("protected_reserve")
    if size <= 0:
        return refuse("zero_size" if binding == "purchase_allocation" else binding)
    evidence["ceiling_rao"] = size
    return CapitalPlan(target, size, None, binding, evidence)
