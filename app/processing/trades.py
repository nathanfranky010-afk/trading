"""Spec 491 stake classification. Amounts stay integers."""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.blockchain.parse import FEE_RATE_DENOMINATOR, StakeLeg
from app.blockchain.runtimes import PROFILES, runtime_profile
from app.core.errors import RuntimeUnsupported
from app.database.models.base import RAO_PER_TAO

FORMULA_VERSION = PROFILES[491].stake_formula
FORMULA_VERSIONS = {spec: profile.stake_formula for spec, profile in PROFILES.items()}
FEE_RATE = 33
TRANSFER_EVENTS = frozenset(
    {"StakeTransferred", "StakeMoved", "StakeSwapped", "StakeAndHotkeyTransferred"}
)


class FeeMismatch(Exception):
    """The integer fee identity failed. The raw event stays; no trade row is written."""

    def __init__(self, detail: str, attributes: list | tuple) -> None:
        super().__init__(detail)
        self.detail = detail
        self.attributes = list(attributes)


@dataclass(frozen=True)
class ClassifiedTrade:
    tx_type: str
    coldkey: str
    hotkey: str
    tao_rao: int
    alpha_rao: int
    fee_rao: int
    tao_gross_rao: int | None
    alpha_gross_rao: int | None
    tao_net_rao: int | None
    fee_asset: str | None
    formula_version: str
    execution_tao_rao: int | None
    execution_alpha_rao: int | None
    execution_price_rao: int | None


def classify_stake(
    event_name: str,
    attributes: list | tuple,
    *,
    market_kind: str,
    companion_events: set[str] | frozenset[str] = frozenset(),
    fee_rate: int = FEE_RATE,
    spec_version: int = 491,
) -> ClassifiedTrade | None:
    """Map one stake event of a spec with golden fixtures. Transfers and unknown names return None."""
    try:
        profile = runtime_profile(spec_version)
    except RuntimeUnsupported as exc:
        raise ValueError(f"spec {spec_version} has no stake formula version") from exc
    if event_name == "StakeAdded":
        trade = _added(profile.stake_added(attributes), market_kind, fee_rate, attributes)
    elif event_name == "StakeRemoved":
        trade = _removed(
            profile.stake_removed(attributes),
            market_kind,
            companion_events,
            fee_rate,
            attributes,
        )
    else:
        return None
    return replace(trade, formula_version=profile.stake_formula)


def execution_price_rao(tao_rao: int, alpha_rao: int) -> int | None:
    """Rao of TAO per 1 alpha, the same unit as spot `price_rao`."""
    if alpha_rao == 0:
        return None
    return (tao_rao * RAO_PER_TAO) // alpha_rao


def _added(leg: StakeLeg, market_kind: str, fee_rate: int, attributes: list | tuple) -> ClassifiedTrade:
    if market_kind == "root":
        return _raw(leg, "root_stake_add")
    if market_kind != "alpha_amm":
        raise FeeMismatch(f"market kind {market_kind} has no stake mapping", attributes)
    expected = (leg.tao_rao * fee_rate) // FEE_RATE_DENOMINATOR
    if leg.fee_rao != expected:
        raise FeeMismatch(
            f"fee {leg.fee_rao} != ({leg.tao_rao} * {fee_rate}) // {FEE_RATE_DENOMINATOR}",
            attributes,
        )
    tao_net = leg.tao_rao - leg.fee_rao
    return ClassifiedTrade(
        tx_type="alpha_buy",
        coldkey=leg.coldkey,
        hotkey=leg.hotkey,
        tao_rao=leg.tao_rao,
        alpha_rao=leg.alpha_rao,
        fee_rao=leg.fee_rao,
        tao_gross_rao=leg.tao_rao,
        alpha_gross_rao=leg.alpha_rao,
        tao_net_rao=tao_net,
        fee_asset="TAO",
        formula_version=FORMULA_VERSION,
        execution_tao_rao=tao_net,
        execution_alpha_rao=leg.alpha_rao,
        execution_price_rao=execution_price_rao(tao_net, leg.alpha_rao),
    )


def _removed(
    leg: StakeLeg,
    market_kind: str,
    companion_events: set[str] | frozenset[str],
    fee_rate: int,
    attributes: list | tuple,
) -> ClassifiedTrade:
    if leg.fee_rao == 0 and companion_events & TRANSFER_EVENTS:
        return _raw(leg, "stake_transfer")
    if market_kind == "root":
        return _raw(leg, "root_stake_remove")
    if market_kind != "alpha_amm":
        raise FeeMismatch(f"market kind {market_kind} has no stake mapping", attributes)
    alpha_gross = leg.alpha_rao + leg.fee_rao
    expected = (alpha_gross * fee_rate) // FEE_RATE_DENOMINATOR
    if leg.fee_rao != expected:
        raise FeeMismatch(
            f"fee {leg.fee_rao} != ({alpha_gross} * {fee_rate}) // {FEE_RATE_DENOMINATOR}",
            attributes,
        )
    return ClassifiedTrade(
        tx_type="alpha_sell",
        coldkey=leg.coldkey,
        hotkey=leg.hotkey,
        tao_rao=leg.tao_rao,
        alpha_rao=leg.alpha_rao,
        fee_rao=leg.fee_rao,
        tao_gross_rao=leg.tao_rao,
        alpha_gross_rao=alpha_gross,
        tao_net_rao=None,
        fee_asset="ALPHA",
        formula_version=FORMULA_VERSION,
        execution_tao_rao=leg.tao_rao,
        execution_alpha_rao=alpha_gross,
        execution_price_rao=execution_price_rao(leg.tao_rao, alpha_gross),
    )


def _raw(leg: StakeLeg, tx_type: str) -> ClassifiedTrade:
    return ClassifiedTrade(
        tx_type=tx_type,
        coldkey=leg.coldkey,
        hotkey=leg.hotkey,
        tao_rao=leg.tao_rao,
        alpha_rao=leg.alpha_rao,
        fee_rao=leg.fee_rao,
        tao_gross_rao=None,
        alpha_gross_rao=None,
        tao_net_rao=None,
        fee_asset=None,
        formula_version=FORMULA_VERSION,
        execution_tao_rao=None,
        execution_alpha_rao=None,
        execution_price_rao=None,
    )
