"""Stored-score reads for screening. Selects only. No chain calls."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, text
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

    def pinned(self, lifecycle_id: int, block: int, score_version: str, revision: int) -> dict | None:
        """One score from the publication at this block and revision. Later revisions are ignored."""
        self._prepare()
        if not _publications_ready(self.session):
            return None
        payload = self.session.execute(
            text(
                "SELECT payload FROM btis.score_publications "
                "WHERE block_number = :block AND score_version = :score_version AND revision = :revision "
                "ORDER BY network, block_hash LIMIT 1"
            ),
            {"block": block, "score_version": score_version, "revision": revision},
        ).scalar()
        if payload is None:
            return None
        body = json.loads(payload) if isinstance(payload, str) else payload
        for row in body.get("rows", []):
            if int(row["lifecycle_id"]) == lifecycle_id and int(row["as_of_block"]) == block:
                return row
        return None

    def ranked_at(self, block: int, score_version: str, revision: int, limit: int) -> tuple[dict, ...]:
        """Ranked rows at one publication. This does not read the newest block in the table."""
        self._prepare()
        if not _publications_ready(self.session):
            return ()
        payload = self.session.execute(
            text(
                "SELECT payload FROM btis.score_publications "
                "WHERE block_number = :block AND score_version = :score_version AND revision = :revision "
                "ORDER BY network, block_hash LIMIT 1"
            ),
            {"block": block, "score_version": score_version, "revision": revision},
        ).scalar()
        if payload is None:
            return ()
        body = json.loads(payload) if isinstance(payload, str) else payload
        scored = [row for row in body.get("rows", []) if row.get("score") is not None and int(row["as_of_block"]) == block]
        scored.sort(key=lambda row: (row.get("rank") is None, row.get("rank") or 0, int(row["lifecycle_id"])))
        return tuple(scored[:limit])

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


def _publications_ready(session: Session) -> bool:
    found = session.execute(text("SELECT to_regclass('btis.score_publications')")).scalar()
    return found is not None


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
