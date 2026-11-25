"""The settings schema uses the strategy validators. A bad value is not replaced by a default."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.errors import ConfigError
from app.strategy.baselines import BuyAndHold, HoldTao
from app.strategy.breakout import BreakoutStrategy
from app.strategy.capital_flow import CapitalFlowStrategy
from app.strategy.fusion import FusionStrategy
from app.strategy.fusion import _WEIGHTS as FUSION_WEIGHTS
from app.strategy.liquidity import LiquidityStrategy
from app.strategy.mean_reversion import MeanReversionStrategy
from app.strategy.ml import MachineLearningStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.protocol import UnconfiguredStrategy
from app.strategy.publish import research_registry
from app.strategy.regime import RegimeFilter
from app.strategy.relative_value import RelativeValueStrategy
from app.strategy.rotation import RotationStrategy
from app.strategy.schema import catalog, normalize
from app.strategy.whale import WhaleStrategy

_CLASSES = (
    HoldTao,
    BuyAndHold,
    MomentumStrategy,
    MeanReversionStrategy,
    CapitalFlowStrategy,
    WhaleStrategy,
    BreakoutStrategy,
    RotationStrategy,
    RelativeValueStrategy,
    RegimeFilter,
    FusionStrategy,
    LiquidityStrategy,
    MachineLearningStrategy,
    UnconfiguredStrategy,
)


def test_catalog_covers_the_research_rules_and_liquidity_stays_unregistered() -> None:
    names = {item.name for item in catalog()}
    assert names == {cls.name for cls in _CLASSES}
    assert set(FUSION_WEIGHTS) == {
        "price_momentum",
        "capital_flow",
        "whale_behavior",
        "volume",
        "technical",
        "liquidity",
    }
    assert "liquidity" not in research_registry()._entries
    liquidity = next(item for item in catalog() if item.name == "liquidity")
    assert [field.key for field in liquidity.fields if field.default is None] == ["sizes_rao", "min_reserve_rao"]
    assert any(item.name == "max_price_impact" for item in liquidity.context)


@pytest.mark.parametrize("cls", [item for item in _CLASSES if item.name != "liquidity"])
def test_an_empty_map_matches_the_class_default(cls: type) -> None:
    strategy = cls()
    normalized = normalize(cls.name, {})
    assert normalized.version == "0"
    assert normalized.canonical == strategy.validate_config({})
    assert normalized.canonical == cls().validate_config(normalized.parameters)


def test_unknown_boolean_and_nonfinite_values_are_rejected() -> None:
    with pytest.raises(ConfigError, match="unknown parameter"):
        normalize("momentum", {"ema_fast": 12, "extra": 1})
    with pytest.raises(ConfigError, match="integer"):
        normalize("momentum", {"ema_fast": True})
    with pytest.raises(ConfigError, match="integer"):
        normalize("momentum", {"ema_fast": 12.5})
    with pytest.raises(ConfigError, match="exact decimal"):
        normalize("momentum", {"volume_ratio_min": 1.5})
    with pytest.raises(ConfigError, match="exact decimal"):
        normalize("momentum", {"volume_ratio_min": "NaN"})
    with pytest.raises(ConfigError, match="slow EMA"):
        normalize("momentum", {"ema_fast": 30, "ema_slow": 12})


def test_capital_flow_windows_stay_on_the_two_stored_intervals() -> None:
    with pytest.raises(ConfigError, match="15m or 1h"):
        normalize("capital_flow", {"windows": ["5m", "1h"]})
    normalized = normalize("capital_flow", {"windows": ["15m", "1h"]})
    assert normalized.canonical == CapitalFlowStrategy().validate_config({})


def test_rotation_default_interval_remains_four_hours() -> None:
    rotation = next(item for item in catalog() if item.name == "rotation")
    interval = next(field for field in rotation.fields if field.key == "interval")
    assert interval.default == "4h"
    assert normalize("rotation", {}).parameters["interval"] == "4h"


def test_liquidity_blanks_stay_blank_and_a_complete_map_validates() -> None:
    with pytest.raises(ConfigError, match="missing parameter sizes_rao"):
        normalize("liquidity", {})
    with pytest.raises(ConfigError, match="sizes_rao"):
        normalize("liquidity", {"sizes_rao": [], "min_reserve_rao": 1})
    with pytest.raises(ConfigError, match="integer"):
        normalize("liquidity", {"sizes_rao": [1], "min_reserve_rao": True})
    normalized = normalize("liquidity", {"sizes_rao": [1_000_000_000], "min_reserve_rao": 2_000_000_000})
    assert normalized.canonical == LiquidityStrategy().validate_config(normalized.parameters)


def test_benchmarks_and_the_learning_gate_keep_their_contracts() -> None:
    with pytest.raises(ConfigError, match="unknown parameter"):
        normalize("hold_tao", {"ema_fast": 12})
    with pytest.raises(ConfigError, match="data gate"):
        normalize("machine_learning", {"enabled": True})
    learned = normalize("machine_learning", {})
    assert learned.parameters["enabled"] is False
    assert learned.canonical == MachineLearningStrategy().validate_config({})


def test_formula_constants_are_not_search_fields() -> None:
    fusion = next(item for item in catalog() if item.name == "fusion")
    assert fusion.fields[0].optimization_eligible is False
    assert "20" in next(rule.statement for rule in fusion.fixed if rule.name == "weights")
    searchable = {
        field.key
        for item in catalog()
        for field in item.fields
        if field.optimization_eligible
    }
    assert "ema_fast" in searchable
    assert "windows" not in searchable
    assert "enabled" not in searchable
    assert "sizes_rao" not in searchable
