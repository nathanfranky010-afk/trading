"""Write and read append-only score publications. The analytics worker does not run DDL."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.application.score_publication import (
    Publication,
    PublicationIdentity,
    PublicationMeta,
    ScorePublicationBook,
    canonical_payload,
    component_dict,
    payload_checksum,
    score_row_dict,
)
from app.core.errors import ConfigError
from app.database.models import Block, OpportunityScore, ScoreComponent

_MISSING = (
    "score_publications is missing; run alembic upgrade as btis_migrate on a _test database"
)


def publications_ready(session: Session) -> bool:
    found = session.execute(text("SELECT to_regclass('btis.score_publications')")).scalar()
    return found is not None


class SqlPublicationBook(ScorePublicationBook):
    """PostgreSQL log. Rows are inserted. Updates and deletes are rejected by a trigger."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session

    def revisions(self, identity: PublicationIdentity) -> tuple[Publication, ...]:
        rows = self.session.execute(
            text(
                "SELECT revision, checksum, payload, watermarks, config_version, rule_version, "
                "chain_settings_version, dataset_revision, published_at "
                "FROM btis.score_publications "
                "WHERE network = :network AND block_number = :block_number "
                "AND block_hash = :block_hash AND score_version = :score_version "
                "ORDER BY revision"
            ),
            _identity(identity),
        ).mappings()
        return tuple(_row(identity, dict(row)) for row in rows)

    def publish(
        self,
        identity: PublicationIdentity,
        rows: list[dict],
        components: list[dict],
        meta: PublicationMeta,
    ) -> Publication:
        payload = canonical_payload(rows, components)
        digest = payload_checksum(payload)
        for item in self.revisions(identity):
            if item.checksum == digest and item.payload == payload:
                return item
        revision = 1 + max((item.revision for item in self.revisions(identity)), default=0)
        self.session.execute(
            text(
                "INSERT INTO btis.score_publications ("
                "network, block_number, block_hash, score_version, revision, checksum, payload, "
                "watermarks, config_version, rule_version, chain_settings_version, dataset_revision, "
                "published_at, execution_enabled"
                ") VALUES ("
                ":network, :block_number, :block_hash, :score_version, :revision, :checksum, "
                ":payload, CAST(:watermarks AS jsonb), :config_version, :rule_version, "
                ":chain_settings_version, :dataset_revision, :published_at, FALSE"
                ")"
            ),
            {
                **_identity(identity),
                "revision": revision,
                "checksum": digest,
                "payload": payload,
                "watermarks": json.dumps(meta.watermarks, sort_keys=True),
                "config_version": meta.config_version,
                "rule_version": meta.rule_version,
                "chain_settings_version": meta.chain_settings_version,
                "dataset_revision": meta.dataset_revision,
                "published_at": meta.published_at,
            },
        )
        stored = Publication(identity, revision, digest, payload, meta)
        return stored


def seal_stored_block(session: Session, block_number: int, score_version: str) -> Publication | None:
    """Publish the block's stored scores. Identical input is a no-op. A difference is the next revision."""
    pending = list(session.info.get("pending_score_replacements") or [])
    book = session.info.get("score_publications")
    if not isinstance(book, ScorePublicationBook):
        if not publications_ready(session):
            if pending:
                raise ConfigError(_MISSING)
            return None
        book = SqlPublicationBook(session)
    stored_rows = list(
        session.scalars(
            select(OpportunityScore).where(
                OpportunityScore.as_of_block == block_number,
                OpportunityScore.score_version == score_version,
            )
        ).all()
    )
    stored_parts = list(
        session.scalars(
            select(ScoreComponent).where(
                ScoreComponent.as_of_block == block_number,
                ScoreComponent.score_version == score_version,
            )
        ).all()
    )
    identity = _identity_for(session, block_number, score_version)
    meta = _meta(session)
    current_rows = [score_row_dict(row) for row in stored_rows]
    current_parts = [component_dict(row) for row in stored_parts]
    published = book.publish(identity, current_rows, current_parts, meta)
    if pending:
        replaced = {int(item["lifecycle_id"]): item for item in current_rows}
        part_map = {(int(item["lifecycle_id"]), str(item["factor"])): item for item in current_parts}
        for row_dict, part_dicts in pending:
            if int(row_dict["as_of_block"]) != block_number or str(row_dict["score_version"]) != score_version:
                continue
            replaced[int(row_dict["lifecycle_id"])] = row_dict
            for part in part_dicts:
                part_map[(int(part["lifecycle_id"]), str(part["factor"]))] = part
        published = book.publish(identity, list(replaced.values()), list(part_map.values()), meta)
    session.info["pending_score_replacements"] = []
    return published


def _identity_for(session: Session, block_number: int, score_version: str) -> PublicationIdentity:
    network = str(session.info.get("score_network") or "finney")
    block_hash = session.info.get("score_block_hash")
    if not isinstance(block_hash, str):
        block = session.get(Block, block_number)
        block_hash = "" if block is None or not getattr(block, "block_hash", None) else str(block.block_hash)
    return PublicationIdentity(network, block_number, block_hash, score_version)


def _meta(session: Session) -> PublicationMeta:
    stored = session.info.get("score_publication_meta")
    if isinstance(stored, PublicationMeta):
        return stored
    return PublicationMeta(
        {
            "candle_block": None,
            "correlation_block": None,
            "flow_block": None,
            "regime_block": None,
            "whale_block": None,
        },
        "research-snapshot-v1",
        "btas-score-pctrank-v1",
        "chain-settings-v1",
        None,
        datetime.now(timezone.utc).isoformat(),
    )


def _identity(identity: PublicationIdentity) -> dict:
    return {
        "network": identity.network,
        "block_number": identity.block_number,
        "block_hash": identity.block_hash,
        "score_version": identity.score_version,
    }


def _row(identity: PublicationIdentity, row: dict) -> Publication:
    payload = row["payload"]
    if not isinstance(payload, str):
        payload = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    published = row["published_at"]
    meta = PublicationMeta(
        watermarks=dict(row["watermarks"] or {}),
        config_version=str(row["config_version"]),
        rule_version=str(row["rule_version"]),
        chain_settings_version=str(row["chain_settings_version"]),
        dataset_revision=None if row["dataset_revision"] is None else str(row["dataset_revision"]),
        published_at=published.isoformat() if isinstance(published, datetime) else str(published),
    )
    return Publication(identity, int(row["revision"]), str(row["checksum"]), payload, meta)
