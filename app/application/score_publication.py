"""Append-only score publications. Checksums and revisions. No database driver."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any


def canonical_payload(rows: list[dict], components: list[dict]) -> str:
    """Stable JSON for one publication. Decimal values are already strings."""
    body = {
        "components": sorted(components, key=lambda row: (int(row["lifecycle_id"]), str(row["factor"]))),
        "rows": sorted(rows, key=lambda row: int(row["lifecycle_id"])),
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def payload_checksum(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def row_hash(payload: str) -> str:
    return payload_checksum(payload)


def _json_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    return value


def score_row_dict(row: Any) -> dict:
    return {
        "as_of_block": int(row.as_of_block),
        "coverage": _json_ready(row.coverage),
        "excluded_reason": row.excluded_reason,
        "lifecycle_id": int(row.lifecycle_id),
        "rank": None if row.rank is None else int(row.rank),
        "score": None if row.score is None else format(row.score, "f"),
        "score_version": str(row.score_version),
    }


def component_dict(row: Any) -> dict:
    return {
        "as_of_block": int(row.as_of_block),
        "contribution": None if row.contribution is None else format(row.contribution, "f"),
        "evidence": _json_ready(row.evidence),
        "factor": str(row.factor),
        "factor_score": None if row.factor_score is None else format(row.factor_score, "f"),
        "lifecycle_id": int(row.lifecycle_id),
        "score_version": str(row.score_version),
        "weight_pct": format(row.weight_pct, "f"),
    }


@dataclass(frozen=True)
class PublicationIdentity:
    network: str
    block_number: int
    block_hash: str
    score_version: str


@dataclass(frozen=True)
class PublicationMeta:
    watermarks: dict
    config_version: str
    rule_version: str
    chain_settings_version: str
    dataset_revision: str | None
    published_at: str


@dataclass(frozen=True)
class Publication:
    identity: PublicationIdentity
    revision: int
    checksum: str
    payload: str
    meta: PublicationMeta

    def valid(self) -> bool:
        return payload_checksum(self.payload) == self.checksum


class ScorePublicationBook:
    """In-memory append-only log. A matching checksum returns the stored revision."""

    def __init__(self) -> None:
        self.items: list[Publication] = []

    def revisions(self, identity: PublicationIdentity) -> tuple[Publication, ...]:
        return tuple(item for item in self.items if item.identity == identity)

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
        stored = Publication(identity, revision, digest, payload, meta)
        self.items.append(stored)
        return stored

    def read(self, identity: PublicationIdentity, revision: int) -> tuple[Publication | None, str | None]:
        found = next((item for item in self.revisions(identity) if item.revision == revision), None)
        if found is None:
            return None, "not_published"
        if not found.valid():
            return None, "checksum_mismatch"
        return found, None

    def tamper(self, identity: PublicationIdentity, revision: int) -> None:
        """Test helper. Replaces the stored payload and leaves the checksum."""
        for index, item in enumerate(self.items):
            if item.identity == identity and item.revision == revision:
                self.items[index] = Publication(
                    item.identity,
                    item.revision,
                    item.checksum,
                    item.payload + " ",
                    item.meta,
                )
                return
        raise KeyError(revision)
