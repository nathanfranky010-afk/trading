"""Field descriptions for the research rules.

`validate_config` remains the authority for bounds and the canonical JSON identity.
This module rejects a malformed value before that call, so a bad entry is not replaced
by a class default. An omitted key that has a research default is filled with that default.
Liquidity sizes and the minimum reserve have no default and stay absent until supplied.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from app.core.errors import ConfigError
from app.strategy.baselines import BuyAndHold, HoldTao
from app.strategy.breakout import BreakoutStrategy
from app.strategy.capital_flow import CapitalFlowStrategy
from app.strategy.fusion import FusionStrategy
from app.strategy.fusion import _WEIGHTS as FUSION_WEIGHTS
from app.strategy.liquidity import LiquidityStrategy
from app.strategy.mean_reversion import MeanReversionStrategy, RECOVERY_EXIT
from app.strategy.ml import MachineLearningStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.protocol import Strategy, UnconfiguredStrategy
from app.strategy.regime import RegimeFilter
from app.strategy.relative_value import RelativeValueStrategy
from app.strategy.rotation import RotationStrategy
from app.strategy.whale import WhaleStrategy

FLOW_WINDOWS = ("15m", "1h")
FUSION_FACTORS = tuple(FUSION_WEIGHTS)


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    value_type: str
    unit: str
    required: bool
    default: object
    description: str
    optimization_eligible: bool = False


@dataclass(frozen=True)
class FixedRule:
    name: str
    statement: str


@dataclass(frozen=True)
class ContextInput:
    name: str
    statement: str


@dataclass(frozen=True)
class Definition:
    name: str
    version: str
    fields: tuple[Field, ...]
    fixed: tuple[FixedRule, ...]
    context: tuple[ContextInput, ...]


@dataclass(frozen=True)
class Normalized:
    name: str
    version: str
    parameters: dict[str, object]
    canonical: str


_NO_SHORT = FixedRule(
    "no_short",
    "A sell without a stored long is NO_SIGNAL. The rule does not open a short.",
)


def _momentum() -> MomentumStrategy:
    return MomentumStrategy()


def _mean() -> MeanReversionStrategy:
    return MeanReversionStrategy()


def _flow() -> CapitalFlowStrategy:
    return CapitalFlowStrategy()


def _whale() -> WhaleStrategy:
    return WhaleStrategy()


def _breakout() -> BreakoutStrategy:
    return BreakoutStrategy()


def _rotation() -> RotationStrategy:
    return RotationStrategy()


def _relative() -> RelativeValueStrategy:
    return RelativeValueStrategy()


def _regime() -> RegimeFilter:
    return RegimeFilter()


def _fusion() -> FusionStrategy:
    return FusionStrategy()


def _liquidity() -> LiquidityStrategy:
    return LiquidityStrategy()


def _ml() -> MachineLearningStrategy:
    return MachineLearningStrategy()


_FACTORIES: dict[str, Callable[[], Strategy]] = {
    "hold_tao": HoldTao,
    "buy_and_hold": BuyAndHold,
    "momentum": _momentum,
    "mean_reversion": _mean,
    "capital_flow": _flow,
    "whale": _whale,
    "breakout": _breakout,
    "rotation": _rotation,
    "relative_value": _relative,
    "regime": _regime,
    "fusion": _fusion,
    "liquidity": _liquidity,
    "machine_learning": _ml,
    "unconfigured": UnconfiguredStrategy,
}


def catalog() -> tuple[Definition, ...]:
    """Every research rule, including liquidity and the two parameterless baselines."""
    momentum = _momentum()
    mean = _mean()
    flow = _flow()
    whale = _whale()
    breakout = _breakout()
    rotation = _rotation()
    relative = _relative()
    regime = _regime()
    return (
        Definition("hold_tao", HoldTao.version, (), (_baseline("HOLD"),), ()),
        Definition(
            "buy_and_hold",
            BuyAndHold.version,
            (),
            (_baseline("BUY once on an open alpha AMM, then HOLD."),),
            (),
        ),
        Definition(
            "momentum",
            momentum.version,
            (
                Field("ema_fast", "Fast EMA", "integer", "bars", False, momentum.ema_fast, "Positive length. The slow length must be longer.", True),
                Field("ema_slow", "Slow EMA", "integer", "bars", False, momentum.ema_slow, "Smoothing is 2/(length+1), seeded by the first SMA.", True),
                Field("return_bars", "Return lookback", "integer", "bars", False, momentum.return_bars, "Simple return over this many closed bars.", True),
                Field(
                    "volume_ratio_min",
                    "Minimum volume ratio",
                    "decimal",
                    "ratio",
                    False,
                    momentum.volume_ratio_min,
                    "Entry needs the latest volume strictly above this multiple of the prior mean.",
                    True,
                ),
            ),
            (
                FixedRule("net_flow", "BUY needs observed net flow strictly above zero."),
                FixedRule("ema", "The EMA is computed from stored closes. A missing close blocks."),
                _NO_SHORT,
            ),
            (
                ContextInput("closes_rao", "Closed spot prices, in rao. A missing close blocks."),
                ContextInput("volumes_rao", "Closed volumes, in rao. A missing volume blocks."),
                ContextInput("net_flow_rao", "Observed net flow, in rao. NULL stays missing."),
            ),
        ),
        Definition(
            "mean_reversion",
            mean.version,
            (
                Field("lookback", "Lookback", "integer", "prior closes", False, mean.window, "z uses this many earlier closes. The current close is excluded.", True),
                Field("entry_z", "Entry z", "decimal", "z", False, mean.entry_z, "BUY when z is at or below this level and net flow is not negative.", True),
                Field("exit_z", "Exit z", "decimal", "z", False, mean.exit_z, "SELL when z is at or above this level and a long is stored.", True),
                Field("invalidate_z", "Invalidation z", "decimal", "z", False, mean.invalidate_z, "At or below this z, new entries are blocked. A stored long is sold when the stop is on.", True),
                Field("exit_policy", "Exit policy", "text", "version", False, RECOVERY_EXIT,
                      "recovery-only-v0 blocks a new entry at invalidation. invalidation-exit-v1 sells a stored long with reason reversion_invalidated.", False),
                Field("stop_enabled", "Stop", "boolean", "on", False, False,
                      "Opt in to sell a stored long at or below invalidate_z (reversion_stop). Off keeps that long blocked as z_invalidate.", False),
            ),
            (
                FixedRule("z", "z is (price - mean) / sample standard deviation, divisor n - 1. Zero variance returns no z."),
                FixedRule("order", "Invalidation is tested before entry."),
                FixedRule("regime", "Entry and recovery require range_bound. An observed challenger invalidation can exit a long in any regime."),
            ),
            (
                ContextInput("closes_rao", "Closed spot prices, in rao."),
                ContextInput("net_flow_rao", "Observed net flow, in rao."),
                ContextInput("regime", "Latest stored regime label. It is not the two-label confirmation."),
            ),
        ),
        Definition(
            "capital_flow",
            flow.version,
            (
                Field(
                    "windows",
                    "Windows",
                    "intervals",
                    "interval",
                    False,
                    list(flow.windows),
                    "Each name must be 15m or 1h. Both stored windows must confirm.",
                    False,
                ),
                Field("min_volume_rao", "Minimum volume", "integer", "rao", False, flow.min_volume_rao, "Observed buy and sell TAO on the window. The comparison is inclusive.", True),
            ),
            (
                FixedRule("net", "Net flow is buy tao_net minus sell tao_gross. It must equal the supplied trades."),
                FixedRule("factor", "The factor is net flow divided by the opening TAO reserve. A missing reserve blocks."),
                FixedRule("emissions", "Reserve growth with zero trade net is not a buy."),
                _NO_SHORT,
            ),
            (
                ContextInput("flow_windows", "Stored 15m and 1h nets, previous nets, and the trades that sum to the net."),
                ContextInput("opening_reserve_rao", "Opening TAO reserve, in rao. The publisher currently supplies the earliest stored reserve."),
            ),
        ),
        Definition(
            "whale",
            whale.version,
            (
                Field(
                    "reserve_fraction",
                    "Reserve fraction",
                    "decimal",
                    "fraction of opening reserve",
                    False,
                    whale.reserve_fraction,
                    "A fraction in (0, 1]. One percent is 0.01, not 1.",
                    True,
                ),
                Field("repeated", "Repeated trades", "integer", "trades", False, whale.repeated, "Successful buys, or successful sells, of at least this count.", True),
                Field(
                    "price_window_bars",
                    "Price window",
                    "integer",
                    "bars",
                    False,
                    whale.price_window_bars,
                    "Compare the current close with the close this many bars back. The cache's oldest bar is not the window.",
                    True,
                ),
            ),
            (
                FixedRule("size", "A buy qualifies when its gross TAO is at least opening reserve times the fraction."),
                FixedRule("identity", "Separate addresses stay separate. Failed, duplicate, and non-trade events are excluded."),
                _NO_SHORT,
            ),
            (
                ContextInput("whale_trades", "Stored large buys and sells at or before the pinned block."),
                ContextInput("opening_reserve_rao", "Opening TAO reserve, in rao."),
                ContextInput("net_flow_rao", "Observed net flow used as confirmation."),
                ContextInput("closes_rao", "Closes used only to see whether the price rose or fell."),
            ),
        ),
        Definition(
            "breakout",
            breakout.version,
            (
                Field("lookback", "Prior candles", "integer", "candles", False, breakout.lookback, "The prior high excludes the current candle.", True),
                Field(
                    "volume_ratio_min",
                    "Minimum volume ratio",
                    "decimal",
                    "ratio",
                    False,
                    breakout.volume_ratio_min,
                    "Entry needs relative volume strictly above this value.",
                    True,
                ),
            ),
            (
                FixedRule("net_flow", "BUY needs observed net flow strictly above zero."),
                FixedRule("wick", "A high that does not close through the prior high is not an entry."),
                FixedRule("source", "Spot candles and execution candles are not mixed."),
                _NO_SHORT,
            ),
            (
                ContextInput("candles", "Closed candles from one source."),
                ContextInput("net_flow_rao", "Observed net flow, in rao."),
            ),
        ),
        Definition(
            "rotation",
            rotation.version,
            (
                Field("top_n", "Top names", "integer", "names", False, rotation.top_n, "Cash receives the same share as each selected name.", True),
                Field(
                    "interval",
                    "Interval",
                    "text",
                    "bucket",
                    False,
                    rotation.interval,
                    "The research default is 4h. Evaluation must use this interval.",
                    False,
                ),
                Field("min_gap", "Minimum score gap", "decimal", "score", False, rotation.min_gap, "An equal score does not replace a holding.", True),
            ),
            (
                FixedRule("score", "Score is relative strength plus flow ratio minus the risk penalty. It is not scaled to 0–100."),
                FixedRule("ties", "An equal score keeps the lower lifecycle id."),
                FixedRule("universe", "Ended, reused, and inferred rows are left out. A missing ratio blocks."),
                _NO_SHORT,
            ),
            (ContextInput("rotation_candidates", "Open alpha lifecycles. Cost, advantage, and risk stay missing when they are not stored."),),
        ),
        Definition(
            "relative_value",
            relative.version,
            (
                Field("entry_z", "Entry z", "decimal", "residual z", False, relative.entry_z, "Must be negative. The other side uses the negation.", True),
                Field(
                    "min_correlation",
                    "Minimum correlation",
                    "decimal",
                    "Pearson",
                    False,
                    relative.min_correlation,
                    "The threshold is configured. The correlation is measured on the training window.",
                    True,
                ),
            ),
            (
                FixedRule("beta", "Beta is fit on the training logs only. A sign change inside that window is unstable."),
                FixedRule("leakage", "The training window must end before the evaluation window starts."),
                FixedRule("short", "The short weight is 0. A missing short leg blocks."),
            ),
            (
                ContextInput("training_a", "Training prices for the first leg."),
                ContextInput("training_b", "Training prices for the second leg."),
                ContextInput("eval_a", "Later prices for the first leg."),
                ContextInput("eval_b", "Later prices for the second leg."),
            ),
        ),
        Definition(
            "regime",
            regime.version,
            (
                Field("persist", "Confirmations", "integer", "labels", False, regime.persist, "A label must appear at least twice before it replaces the previous label.", True),
                Field(
                    "label_window_bars",
                    "Label window",
                    "integer",
                    "bars",
                    False,
                    regime.label_window_bars,
                    "Labels older than this many five-minute bars are outside the confirmation. The cache's oldest label is not the window.",
                    True,
                ),
                Field(
                    "allowed",
                    "Allowed labels",
                    "label_map",
                    "labels",
                    False,
                    {name: list(labels) for name, labels in regime.allowed.items()},
                    "Map of strategy name to confirming labels. unknown is refused.",
                    False,
                ),
            ),
            (
                FixedRule("source", "The filter reads supplied labels. It does not classify prices."),
                FixedRule("conflict", "Two labels on one block keep the more restrictive one. Unknown comes first."),
            ),
            (ContextInput("regime_history", "Labels at or before the decision block."),),
        ),
        Definition(
            "fusion",
            FusionStrategy.version,
            (
                Field(
                    "optional",
                    "Optional factors",
                    "factors",
                    "factor",
                    False,
                    [],
                    "Names from the six research factors. An empty list means every factor is required.",
                    False,
                ),
            ),
            (
                FixedRule("weights", "Weights stay 20, 25, 20, 15, 10, and 10 for price momentum, capital flow, whale, volume, technical, and liquidity."),
                FixedRule("bands", "Bands stay 80, 65, 40, and 20. The score is not a probability."),
                FixedRule("veto", "A liquidity failure blocks even when every factor is present."),
                _NO_SHORT,
            ),
            (ContextInput("fusion_factors", "Already scaled factor values from 0 to 100. A missing required factor blocks."),),
        ),
        Definition(
            "liquidity",
            LiquidityStrategy.version,
            (
                Field("sizes_rao", "Quote sizes", "rao_list", "rao", True, None, "Positive rao integers. There is no research default.", False),
                Field("min_reserve_rao", "Minimum reserve", "integer", "rao", True, None, "Positive rao integer. There is no research default.", False),
            ),
            (
                FixedRule("impact", "Impact is tao slippage divided by size. A missing slippage stays missing."),
                FixedRule("fee", "A fee already inside the quote is not added again."),
                FixedRule("return", "The scenario return is sell proceeds minus the TAO size, divided by that size."),
            ),
            (
                ContextInput("quotes", "Block-pinned buy and sell quotes at the configured sizes."),
                ContextInput("max_price_impact", "Maximum permitted impact. It is evaluation context, not a measured impact, and it has no default."),
                ContextInput("reserves", "TAO and alpha reserves, in rao. The reserve ratio is not the spot price."),
            ),
        ),
        Definition(
            "machine_learning",
            MachineLearningStrategy.version,
            (
                Field("enabled", "Enabled", "boolean", "gate", False, False, "True is refused. The data gate stays closed.", False),
                Field("feature_schema", "Feature schema", "text", "schema", False, "unavailable", "A feature version must match this schema. Matching does not fit a model.", False),
            ),
            (FixedRule("gate", "The fit is refused. The recorded gate labels are not a measured sample-size minimum."),),
            (ContextInput("features", "Point-in-time feature snapshots. An incompatible version blocks."),),
        ),
        Definition(
            "unconfigured",
            UnconfiguredStrategy.version,
            (),
            (FixedRule("empty", "No trading rule is configured. The decision is BLOCKED."),),
            (),
        ),
    )


def definition(name: str) -> Definition:
    for item in catalog():
        if item.name == name:
            return item
    raise ConfigError(f"unknown strategy {name}")


def normalize(name: str, raw: dict[str, object]) -> Normalized:
    """Return the canonical configuration. A malformed value raises and is not replaced by a default."""
    if not isinstance(raw, dict):
        raise ConfigError("parameters must be a map")
    item = definition(name)
    known = {field.key for field in item.fields}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ConfigError(f"unknown parameter {unknown[0]}")
    parameters: dict[str, object] = {}
    for field in item.fields:
        if field.key not in raw:
            if field.default is None:
                raise ConfigError(f"missing parameter {field.key}")
            parameters[field.key] = _copy(field.default)
            continue
        parameters[field.key] = _coerce(field, raw[field.key])
    strategy = _FACTORIES[name]()
    canonical = strategy.validate_config(parameters)
    return Normalized(name, strategy.version, parameters, canonical)


def _baseline(action: str) -> FixedRule:
    return FixedRule("baseline", f"{action} This rule accepts no parameters.")


def _copy(value: object) -> object:
    if isinstance(value, list):
        return [_copy(item) for item in value]
    if isinstance(value, dict):
        return {key: _copy(item) for key, item in value.items()}
    return value


def _coerce(field: Field, value: object) -> object:
    if field.value_type == "integer":
        return _integer(field.key, value)
    if field.value_type == "decimal":
        return _decimal(field.key, value)
    if field.value_type == "text":
        if not isinstance(value, str) or not value:
            raise ConfigError(f"{field.key} must be a non-empty string")
        return value
    if field.value_type == "boolean":
        if not isinstance(value, bool):
            raise ConfigError(f"{field.key} must be a boolean")
        return value
    if field.value_type == "intervals":
        return _intervals(value)
    if field.value_type == "rao_list":
        return _rao_list(value)
    if field.value_type == "factors":
        return _factors(value)
    if field.value_type == "label_map":
        return _label_map(value)
    raise ConfigError(f"unsupported field {field.key}")


def _integer(key: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{key} must be an integer")
    return value


def _decimal(key: str, value: object) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ConfigError(f"{key} must be an exact decimal")
    if isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, Decimal):
        number = value
    elif isinstance(value, str):
        try:
            number = Decimal(value)
        except Exception as exc:
            raise ConfigError(f"{key} must be an exact decimal") from exc
    else:
        raise ConfigError(f"{key} must be an exact decimal")
    if not number.is_finite():
        raise ConfigError(f"{key} must be an exact decimal")
    return number


def _intervals(value: object) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ConfigError("windows must be a non-empty list of 15m or 1h")
    if any(not isinstance(item, str) or item not in FLOW_WINDOWS for item in value):
        raise ConfigError("windows must be a non-empty list of 15m or 1h")
    return list(value)


def _rao_list(value: object) -> list[int]:
    if not isinstance(value, list) or not value:
        raise ConfigError("sizes_rao must be a non-empty list of positive rao integers")
    sizes = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
            raise ConfigError("sizes_rao must be a non-empty list of positive rao integers")
        sizes.append(item)
    return sizes


def _factors(value: object) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or item not in FUSION_FACTORS for item in value):
        raise ConfigError("optional fusion factors must be names from the research weight map")
    return list(value)


def _label_map(value: object) -> dict[str, list[str]]:
    if not isinstance(value, dict) or not value:
        raise ConfigError("allowed labels must be a map")
    cleaned: dict[str, list[str]] = {}
    for name, labels in value.items():
        if not isinstance(name, str) or not isinstance(labels, list) or not labels:
            raise ConfigError("each regime rule needs a strategy name and at least one label")
        if any(not isinstance(label, str) or not label for label in labels):
            raise ConfigError("each regime rule needs a strategy name and at least one label")
        cleaned[name] = list(labels)
    return cleaned
