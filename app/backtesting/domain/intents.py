"""Order intent produced from a research decision. Size is not invented."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core.errors import ConfigError


@dataclass(frozen=True)
class OrderIntent:
    signal_id: str
    strategy: str
    version: str
    as_of_block: int
    as_of: datetime
    lifecycle_id: int
    netuid: int
    action: str
    requested_size_rao: int | None
    explanation: tuple[str, ...]
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("a backtest intent cannot enable execution")
        if self.requested_size_rao is not None and self.requested_size_rao < 0:
            raise ConfigError("requested size cannot be negative")


@dataclass(frozen=True)
class ExecutionResult:
    """A model refusal or an unpriced outcome. Quantity stays None until a verified model exists."""

    status: str
    reason: str | None
    fill_quantity_rao: int | None
    price_rao: int | None
    fee_rao: int | None
    fee_asset: str | None
