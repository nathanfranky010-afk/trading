"""Strategy registry. One failure does not discard another strategy's decision."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint
from app.database.models.btss import StrategyCheckpoint
from app.strategy.contracts import StrategyContext, StrategyDecision, Signal, signal_from
from app.strategy.eligibility import ineligibility
from app.strategy.protocol import Strategy

INGESTION_STREAM = "live_blocks"
CONSUMER = "btss_registry"
_STATUSES = frozenset({"DRAFT", "RESEARCH", "DISABLED"})


class RegistryInterrupted(Exception):
    """The pass stopped before the ingestion height. The watermark stays on the last completed block."""


@dataclass
class Entry:
    strategy: Strategy
    status: str


class Registry:
    def __init__(self) -> None:
        self._entries: dict[str, Entry] = {}

    def register(self, strategy: Strategy, status: str = "RESEARCH") -> None:
        if status == "VALIDATED":
            raise ConfigError("VALIDATED is assigned outside this registry")
        if status not in _STATUSES:
            raise ConfigError("strategy status is not DRAFT, RESEARCH, or DISABLED")
        self._entries[strategy.name] = Entry(strategy, status)

    def evaluate_one(self, name: str, config: dict[str, object], context: StrategyContext) -> Signal | None:
        entry = self._entries[name]
        if entry.status == "DISABLED":
            return None
        config_hash = entry.strategy.validate_config(config)
        if config_hash != context.config_hash:
            raise ConfigError("config hash does not match the context")
        reason = ineligibility(entry.strategy, context)
        if reason is None:
            decision = entry.strategy.evaluate(context)
        else:
            decision = StrategyDecision(action="BLOCKED", reasons=(reason,), factors=(), blocked_reason=reason)
        return signal_from(entry.strategy.name, entry.strategy.version, context, decision)

    def evaluate_all(
        self, config: dict[str, object], context: StrategyContext
    ) -> tuple[list[Signal | None], tuple[str, ...]]:
        signals: list[Signal | None] = []
        errors: list[str] = []
        for name in sorted(self._entries):
            try:
                signals.append(self.evaluate_one(name, config, context))
            except Exception:
                signals.append(None)
                errors.append(name)
        return signals, tuple(errors)


def advance_checkpoint(session: Session, updated_at: datetime, *, stop_after: int | None = None) -> int:
    """Move the BTSS watermark up to live_blocks. The ingestion row is not written."""
    ingestion = session.get(CollectionCheckpoint, INGESTION_STREAM)
    ingestion_block = None if ingestion is None else ingestion.last_block
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    watermark = 0 if checkpoint is None or checkpoint.watermark_block is None else checkpoint.watermark_block
    processed = 0
    if ingestion_block is not None and watermark < ingestion_block:
        for block in range(watermark + 1, ingestion_block + 1):
            if stop_after is not None and processed >= stop_after:
                session.flush()
                _guard_ingestion(session, ingestion_block)
                raise RegistryInterrupted
            checkpoint = _remember(session, checkpoint, block, updated_at)
            watermark = block
            processed += 1
            session.flush()
    _guard_ingestion(session, ingestion_block)
    return watermark


def _remember(
    session: Session, current: StrategyCheckpoint | None, block: int, updated_at: datetime
) -> StrategyCheckpoint:
    if current is None:
        current = StrategyCheckpoint(consumer=CONSUMER, watermark_block=block, updated_at=updated_at)
        session.add(current)
        return current
    current.watermark_block = block
    current.updated_at = updated_at
    return current


def _guard_ingestion(session: Session, ingestion_block: int | None) -> None:
    stored = session.get(CollectionCheckpoint, INGESTION_STREAM)
    observed = None if stored is None else stored.last_block
    if observed != ingestion_block:
        raise RuntimeError("registry pass changed the ingestion checkpoint")
