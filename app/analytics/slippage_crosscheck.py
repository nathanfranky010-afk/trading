"""Paper-fill slippage against one baseline: the spot price.

Stake and unstake both use spot. A 1:1 TAO-to-alpha ideal is not a baseline.
The result sits beside price_impact and is not added to it. execution_enabled
stays false. This is a simulated observation.
"""

from __future__ import annotations

from decimal import Decimal

from app.analytics.liquidity import price_impact


def adverse_slippage_vs_spot(*, side: str, execution_price_rao: int, spot_rao: int) -> Decimal | None:
    """Fraction by which the fill is worse than spot. The same baseline for both sides."""
    if spot_rao <= 0 or side not in {"stake", "unstake"}:
        return None
    if side == "stake":
        gap = Decimal(execution_price_rao) - Decimal(spot_rao)
    else:
        gap = Decimal(spot_rao) - Decimal(execution_price_rao)
    return gap / Decimal(spot_rao)


def compare_to_impact(
    *,
    side: str,
    execution_price_rao: int,
    spot_rao: int,
    tao_slippage_rao: int | None,
    size_rao: int,
) -> dict:
    """Report spot slippage and the stored impact. Do not sum them."""
    spot = adverse_slippage_vs_spot(side=side, execution_price_rao=execution_price_rao, spot_rao=spot_rao)
    impact = price_impact(tao_slippage_rao, size_rao)
    return {
        "baseline": "spot",
        "charged_twice": False,
        "execution_enabled": False,
        "price_impact": None if impact is None else format(impact, "f"),
        "side": side,
        "slippage_vs_spot": None if spot is None else format(spot, "f"),
    }
