"""In-memory book over the saved synthetic market fixture. Reads stay on the pin."""

from __future__ import annotations

import json
from typing import Any

from app.application.chain_settings import ChainCatalog
from app.application.market_screen import BlockPin, Membership, Observation, StoredScore
from app.application.research_snapshot import QuoteView
from app.application.score_publication import (
    Publication,
    PublicationIdentity,
    PublicationMeta,
    ScorePublicationBook,
)


class FixtureBook:
    """One synthetic dataset. Later rows do not rewrite a published payload."""

    def __init__(self, data: dict, catalog: ChainCatalog) -> None:
        self.data = data
        self.catalog = catalog
        self.publications = ScorePublicationBook()
        self.extra_pools: list[dict] = []
        self.late_records: list[dict] = []
        meta = _meta(data)
        for item in data["publications"]:
            identity = PublicationIdentity(
                str(item["network"]),
                int(item["block_number"]),
                str(item["block_hash"]),
                str(item["score_version"]),
            )
            self.publications.publish(identity, list(item["rows"]), list(item["components"]), meta)

    def block(self, number: int) -> BlockPin | None:
        for row in self.data["blocks"]:
            if int(row["number"]) == number:
                return BlockPin(number, str(row["block_hash"]))
        return None

    def block_time(self, number: int) -> str | None:
        for row in self.data["blocks"]:
            if int(row["number"]) == number:
                return None if row.get("block_time") is None else str(row["block_time"])
        return None

    def members(self, block: int) -> tuple[Membership, ...]:
        rows = []
        for row in self.data["lifecycles"]:
            if int(row["first_seen_block"]) > block:
                continue
            ended = None if row.get("ended_block") is None else int(row["ended_block"])
            rows.append(
                Membership(
                    int(row["lifecycle_id"]),
                    int(row["netuid"]),
                    str(row["market_kind"]),
                    int(row["first_seen_block"]),
                    ended,
                )
            )
        return tuple(rows)

    def scores(self, block: int, version: str, revision: int) -> tuple[StoredScore, ...]:
        found = self._payload(block, version, revision)
        if found is None:
            return ()
        body = json.loads(found.payload)
        return tuple(
            StoredScore(
                int(row["lifecycle_id"]),
                None if row["score"] is None else str(row["score"]),
                None if row["rank"] is None else int(row["rank"]),
                None if row["excluded_reason"] is None else str(row["excluded_reason"]),
            )
            for row in body["rows"]
            if int(row["as_of_block"]) == block and str(row["score_version"]) == version
        )

    def observations(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[Observation, ...]:
        wanted = set(lifecycle_ids)
        found = []
        for row in list(self.data["pools"]) + self.extra_pools:
            if int(row["block_number"]) != block or int(row["lifecycle_id"]) not in wanted:
                continue
            reserve = None if row.get("tao_reserve_rao") is None else str(row["tao_reserve_rao"])
            spot = None if row.get("spot_price_rao") is None else str(row["spot_price_rao"])
            found.append(Observation(int(row["lifecycle_id"]), reserve, spot))
        return tuple(found)

    def signals(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[tuple[int, str], ...]:
        wanted = set(lifecycle_ids)
        return tuple(
            (int(row["lifecycle_id"]), str(row["action"]))
            for row in self.data.get("signals", [])
            if int(row["block_number"]) == block and int(row["lifecycle_id"]) in wanted
        )

    def publication(self, identity: PublicationIdentity, revision: int) -> tuple[Publication | None, str | None]:
        return self.publications.read(identity, revision)

    def runtime_supported(self, block: int) -> bool:
        row = self._snapshot(block)
        if row is None:
            return False
        return bool(row["runtime_supported"])

    def warmup_buckets(self, block: int) -> int | None:
        row = self._snapshot(block)
        if row is None:
            return None
        value = row.get("warmup_buckets")
        return None if value is None else int(value)

    def watermark_stale(self, block: int) -> bool:
        row = self._snapshot(block)
        if row is None:
            return True
        return bool(row["watermark_stale"])

    def components(self, block: int, version: str, revision: int, lifecycle_id: int) -> tuple[dict, ...]:
        found = self._payload(block, version, revision)
        if found is None:
            return ()
        body = json.loads(found.payload)
        return tuple(
            dict(row)
            for row in body["components"]
            if int(row["lifecycle_id"]) == lifecycle_id and int(row["as_of_block"]) == block
        )

    def quotes(self, block: int, lifecycle_id: int) -> tuple[QuoteView, ...]:
        rows = []
        for row in self.data["quotes"]:
            if int(row["block_number"]) != block or int(row["lifecycle_id"]) != lifecycle_id:
                continue
            rows.append(
                QuoteView(
                    lifecycle_id,
                    block,
                    str(row["direction"]),
                    int(row["size_rao"]),
                    None if row.get("output_rao") is None else int(row["output_rao"]),
                    None if row.get("fee_rao") is None else int(row["fee_rao"]),
                    None if row.get("slippage_rao") is None else int(row["slippage_rao"]),
                )
            )
        return tuple(rows)

    def flows(self, block: int, lifecycle_id: int) -> tuple[dict, ...]:
        return tuple(
            dict(row)
            for row in self.data.get("flows", [])
            if int(row["lifecycle_id"]) == lifecycle_id and int(row["as_of_block"]) <= block
        )

    def whales(self, block: int, lifecycle_id: int) -> tuple[dict, ...]:
        return tuple(
            dict(row)
            for row in self.data.get("whales", [])
            if int(row["lifecycle_id"]) == lifecycle_id and int(row["block_number"]) <= block
        )

    def quality_issues(self, lifecycle_id: int, block: int) -> tuple[str, ...]:
        return tuple(
            str(row["code"])
            for row in self.data.get("quality_issues", [])
            if int(row["lifecycle_id"]) == lifecycle_id and int(row["block_number"]) <= block and row.get("closed") is not True
        )

    def end_reason(self, lifecycle_id: int) -> str | None:
        for row in self.data["lifecycles"]:
            if int(row["lifecycle_id"]) == lifecycle_id:
                reason = row.get("end_reason")
                return None if reason is None else str(reason)
        return None

    def publish_more(self, item: dict) -> Publication:
        identity = PublicationIdentity(
            str(item["network"]),
            int(item["block_number"]),
            str(item["block_hash"]),
            str(item["score_version"]),
        )
        return self.publications.publish(identity, list(item["rows"]), list(item["components"]), _meta(self.data))

    def append_pool(self, row: dict) -> None:
        self.extra_pools.append(dict(row))

    def append_late_record(self, row: dict) -> None:
        self.late_records.append(dict(row))

    def _snapshot(self, block: int) -> dict | None:
        for row in self.data["snapshots"]:
            if int(row["block_number"]) == block:
                return row
        return None

    def _payload(self, block: int, version: str, revision: int) -> Publication | None:
        pin = self.block(block)
        if pin is None or pin.block_hash is None:
            return None
        identity = PublicationIdentity(str(self.data["network"]), block, pin.block_hash, version)
        found, reason = self.publications.read(identity, revision)
        if reason is not None or found is None:
            return None
        return found


def _meta(data: dict) -> PublicationMeta:
    raw: dict[str, Any] = data["publication_meta"]
    return PublicationMeta(
        watermarks=dict(raw["watermarks"]),
        config_version=str(raw["config_version"]),
        rule_version=str(raw["rule_version"]),
        chain_settings_version=str(raw["chain_settings_version"]),
        dataset_revision=None if raw.get("dataset_revision") is None else str(raw["dataset_revision"]),
        published_at=str(raw["published_at"]),
    )
