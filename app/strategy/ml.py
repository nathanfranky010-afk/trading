"""Machine-learning gate. The data gate is closed, so this module does not fit a model."""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.core.errors import ConfigError
from app.strategy.contracts import StrategyContext, StrategyDecision

GATE_FAILURES = (
    "spot_or_execution_prices_absent",
    "observed_span_208_blocks",
    "features_and_tao_usd_empty",
    "outcome_horizon_absent",
)


@dataclass(frozen=True)
class SampleRow:
    block_number: int


class MachineLearningStrategy:
    name = "machine_learning"
    version = "0"
    lookback = 0
    requires_quote = False

    def __init__(self) -> None:
        self.feature_schema = "unavailable"

    def validate_config(self, config: dict[str, object]) -> str:
        if config.get("enabled") is True:
            raise ConfigError("the machine-learning data gate is not met")
        schema = config.get("feature_schema", self.feature_schema)
        if not isinstance(schema, str) or not schema:
            raise ConfigError("the feature schema must be a non-empty string")
        self.feature_schema = schema
        payload = {"enabled": False, "feature_schema": schema}
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def required_features(self) -> tuple[str, ...]:
        return ()

    def evaluate(self, context: StrategyContext) -> StrategyDecision:
        versions = {feature.feature_version for feature in context.features}
        if versions and versions != {self.feature_schema}:
            return _blocked("feature_version")
        return _blocked("data_gate")

    def explain(self, decision: StrategyDecision) -> tuple[str, ...]:
        return decision.reasons


def fit_baseline(rows: tuple[SampleRow, ...], schema: str) -> None:
    """Refuse to fit. The arguments are accepted so a later call site cannot skip the gate."""
    del rows, schema
    raise ConfigError("the machine-learning data gate is not met")


def chronological_split(
    rows: tuple[SampleRow, ...],
    *,
    train_end: int,
    embargo: int,
    test_start: int,
) -> tuple[tuple[SampleRow, ...], tuple[SampleRow, ...]]:
    """Training rows end before the embargo. The test window starts at or after `test_start`."""
    if embargo < 0 or test_start < train_end:
        raise ConfigError("the test window must start after the training window")
    train = tuple(row for row in rows if row.block_number < train_end - embargo)
    test = tuple(row for row in rows if row.block_number >= test_start)
    return train, test


def _blocked(reason: str) -> StrategyDecision:
    return StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
