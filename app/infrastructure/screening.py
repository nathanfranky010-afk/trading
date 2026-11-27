"""Stored-score reads for screening. Selects only. No chain calls."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.application.screening import Gate, WorkerFact
from app.database.models import CollectionCheckpoint, OpportunityScore, ScoreComponent, SystemHealth


class SqlScreeningReader:
    def __init__(self, session: Session) -> None:
        self.session = session
        self._prepared = False

    def gate(self, *, consistent: bool, stream: str) -> Gate:
        self._prepare()
        if consistent and self.session.scalars(
            select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream.like("analytics_%"))
        ).first() is None:
            return Gate("not_ready", None, None, None)
        checkpoint = self.session.get(CollectionCheckpoint, stream)
        if checkpoint is None:
            return Gate("coverage_gap", stream, None, None)
        return Gate("ready", checkpoint.stream, checkpoint.last_block, checkpoint.updated_at)

    def ranked(self, limit: int) -> tuple[dict, ...]:
        self._prepare()
        latest = self.session.scalars(select(func.max(OpportunityScore.as_of_block))).first()
        rows = self.session.scalars(
            select(OpportunityScore)
            .where(OpportunityScore.score.is_not(None), OpportunityScore.as_of_block == latest)
            .order_by(OpportunityScore.rank)
            .limit(limit)
        ).all()
        return tuple(_dump(row) for row in rows)

    def latest(self, lifecycle_id: int) -> dict | None:
        self._prepare()
        row = self.session.scalars(
            select(OpportunityScore)
            .where(OpportunityScore.lifecycle_id == lifecycle_id)
            .order_by(OpportunityScore.as_of_block.desc())
        ).first()
        return None if row is None else _dump(row)

    def components(self, lifecycle_id: int, as_of_block: int, score_version: str) -> tuple[dict, ...]:
        self._prepare()
        rows = self.session.scalars(
            select(ScoreComponent).where(
                ScoreComponent.lifecycle_id == lifecycle_id,
                ScoreComponent.as_of_block == as_of_block,
                ScoreComponent.score_version == score_version,
            )
        ).all()
        return tuple(_dump(row) for row in rows)

    def worker(self, stream: str) -> WorkerFact:
        self._prepare()
        sample = self.session.scalars(
            select(SystemHealth)
            .where(SystemHealth.process == f"btas:{stream}")
            .order_by(SystemHealth.sampled_at.desc())
            .limit(1)
        ).first()
        if sample is None:
            return WorkerFact(None, None)
        return WorkerFact(sample.sampled_at, sample.lag_blocks)

    def _prepare(self) -> None:
        if self._prepared:
            return
        self.session.autoflush = False
        if not self.session.in_transaction():
            self.session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
        self._prepared = True


def _dump(row: object) -> dict:
    payload: dict = {}
    for column in row.__table__.columns:  # type: ignore[attr-defined]
        value = getattr(row, column.name)
        if isinstance(value, Decimal):
            value = str(value)
        elif isinstance(value, datetime):
            value = value.isoformat()
        payload[column.name] = value
    return payload
