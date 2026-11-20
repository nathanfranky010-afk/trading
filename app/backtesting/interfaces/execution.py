"""Execution port. The unconfigured model rejects. Observed stake settlement is separate."""

from __future__ import annotations

from typing import Protocol

from app.backtesting.domain.intents import ExecutionResult, OrderIntent


class ExecutionModel(Protocol):
    name: str
    version: str

    def simulate(self, intent: OrderIntent) -> ExecutionResult:
        """Return a rejection. Observed stake settlement does not price an output from reserves."""


class UnconfiguredExecutionModel:
    """No swap model is configured. The result has no quantity and no price."""

    name = "unconfigured"
    version = "0"

    def simulate(self, intent: OrderIntent) -> ExecutionResult:
        del intent
        return ExecutionResult(
            status="rejected",
            reason="no_model_configured",
            fill_quantity_rao=None,
            price_rao=None,
            fee_rao=None,
            fee_asset=None,
        )
