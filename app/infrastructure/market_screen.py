"""Stored reads for one pinned market screen. Five selects, then no further queries."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.market_screen import BlockPin, Membership, Observation, StoredScore
from app.database.models import Block, OpportunityScore, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import StrategySignal


class SqlMarketScreen:
    def __init__(self, session: Session) -> None:
        self.session = session
        self._prepared = False

    def block(self, number: int) -> BlockPin | None:
        self._prepare()
        row = self.session.get(Block, number)
        if row is None:
            return None
        return BlockPin(row.block_number, row.block_hash)

    def members(self, block: int) -> tuple[Membership, ...]:
        self._prepare()
        rows = self.session.scalars(
            select(SubnetLifecycle).where(SubnetLifecycle.first_seen_block <= block).order_by(SubnetLifecycle.id)
        ).all()
        return tuple(
            Membership(row.id, row.netuid, row.market_kind, row.first_seen_block, row.ended_block) for row in rows
        )

    def scores(self, block: int, version: str) -> tuple[StoredScore, ...]:
        self._prepare()
        rows = self.session.scalars(
            select(OpportunityScore).where(
                OpportunityScore.as_of_block == block,
                OpportunityScore.score_version == version,
            )
        ).all()
        return tuple(
            StoredScore(row.lifecycle_id, None if row.score is None else str(row.score), row.rank, row.excluded_reason)
            for row in rows
        )

    def observations(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[Observation, ...]:
        self._prepare()
        if not lifecycle_ids:
            return ()
        rows = self.session.scalars(
            select(SubnetPoolSnapshot).where(
                SubnetPoolSnapshot.block_number == block,
                SubnetPoolSnapshot.lifecycle_id.in_(lifecycle_ids),
            )
        ).all()
        return tuple(
            Observation(row.lifecycle_id, _text(row.tao_reserve_rao), _text(row.spot_price_rao)) for row in rows
        )

    def signals(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[tuple[int, str], ...]:
        self._prepare()
        if not lifecycle_ids:
            return ()
        rows = self.session.scalars(
            select(StrategySignal).where(
                StrategySignal.as_of_block == block,
                StrategySignal.lifecycle_id.in_(lifecycle_ids),
            )
        ).all()
        return tuple((row.lifecycle_id, row.action) for row in rows)

    def _prepare(self) -> None:
        if self._prepared:
            return
        self.session.autoflush = False
        if not self.session.in_transaction():
            self.session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
        self._prepared = True


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)
