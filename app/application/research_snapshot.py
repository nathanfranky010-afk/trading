"""Pinned research shortlist. Extends the market screen with eligibility and a publication pin.

No web framework and no database driver. Thresholds come from the caller.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.application.chain_settings import ChainCatalog, spans_change
from app.application.market_screen import BlockPin, Membership, Observation, StoredScore
from app.application.score_publication import Publication, PublicationIdentity

ELIGIBILITY_VERSION = "shortlist-eligibility-v1"
CHECK_ORDER = (
    "block_not_stored",
    "hash_mismatch",
    "unsupported_runtime",
    "partial_warmup",
    "stale_watermark",
    "checksum_mismatch",
)


@dataclass(frozen=True)
class EligibilityPolicy:
    """Defaults live in config. None of these numbers is a measured BTIS result."""

    version: str
    min_reserve_rao: int
    min_age_blocks: int
    max_round_trip_impact: Decimal
    reference_size_rao: int
    deregistration_risk_excludes: bool
    near_bottom_count: int
    shortlist_cap: int
    immunity_blocks: int | None = None


@dataclass(frozen=True)
class QuoteView:
    lifecycle_id: int
    block_number: int
    direction: str
    size_rao: int
    output_rao: int | None
    fee_rao: int | None
    slippage_rao: int | None


class ResearchBook(Protocol):
    def block(self, number: int) -> BlockPin | None:
        """Stored block pin, or None when the height is absent."""

    def block_time(self, number: int) -> str | None:
        """UTC time of the block, or None when it was not stored."""

    def members(self, block: int) -> tuple[Membership, ...]:
        """Lifecycles already seen at `block`, including later-ended rows."""

    def scores(self, block: int, version: str, revision: int) -> tuple[StoredScore, ...]:
        """Scores for this block, version, and revision only."""

    def observations(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[Observation, ...]:
        """Pool reserve and spot at this block only."""

    def signals(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[tuple[int, str], ...]:
        """Stored signal actions at this block."""

    def publication(self, identity: PublicationIdentity, revision: int) -> tuple[Publication | None, str | None]:
        """The publication, or a typed reason (`checksum_mismatch`, `not_published`)."""

    def runtime_supported(self, block: int) -> bool:
        """False when the window contains an unsupported runtime."""

    def warmup_buckets(self, block: int) -> int | None:
        """Closed lookback buckets available at the decision. None when unknown."""

    def watermark_stale(self, block: int) -> bool:
        """True when an input watermark is behind the decision block."""

    def components(self, block: int, version: str, revision: int, lifecycle_id: int) -> tuple[dict, ...]:
        """Factor rows for one pinned score."""

    def quotes(self, block: int, lifecycle_id: int) -> tuple[QuoteView, ...]:
        """Stored runtime quotes at this block. Missing sizes are absent, not interpolated."""

    def flows(self, block: int, lifecycle_id: int) -> tuple[dict, ...]:
        """Net stake flow windows available at the decision."""

    def whales(self, block: int, lifecycle_id: int) -> tuple[dict, ...]:
        """Whale events recorded at or before the decision."""

    def quality_issues(self, lifecycle_id: int, block: int) -> tuple[str, ...]:
        """Open data-quality issues on blocks the factors use."""

    def end_reason(self, lifecycle_id: int) -> str | None:
        """`deregistered` when the end was a deregistration. None when the row is open or unknown."""


@dataclass(frozen=True)
class ResearchSnapshot:
    status: str
    check: str | None
    decision: dict | None
    counts: dict | None
    reason_totals: dict
    rows: tuple[dict, ...]
    shortlist: tuple[dict, ...]
    historical_mode: str
    settings_gaps: tuple[str, ...]
    settings_span: bool
    availability: str

    def canonical(self) -> str:
        body = {
            "availability": self.availability,
            "check": self.check,
            "counts": self.counts,
            "decision": self.decision,
            "historical_mode": self.historical_mode,
            "reason_totals": self.reason_totals,
            "settings_gaps": list(self.settings_gaps),
            "settings_span": self.settings_span,
            "shortlist": list(self.shortlist),
            "status": self.status,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def get_snapshot_status(
    book: ResearchBook,
    *,
    network: str,
    block: int,
    block_hash: str | None,
    score_version: str,
    revision: int,
    policy: EligibilityPolicy,
    catalog: ChainCatalog,
    config_version: str,
    dataset_revision: str | None,
    required_buckets: int,
    schema_version: str = "btis",
    window_end: int | None = None,
) -> ResearchSnapshot:
    """Cohort, eligibility, and the capped shortlist for one pinned publication."""
    identity = PublicationIdentity(network, block, block_hash or "", score_version)
    pinned = book.block(block)
    if pinned is None:
        return _blocked("block_not_stored", identity, revision, config_version, dataset_revision, catalog, schema_version)
    if block_hash is not None and pinned.block_hash != block_hash:
        return _blocked("hash_mismatch", identity, revision, config_version, dataset_revision, catalog, schema_version)
    if not book.runtime_supported(block):
        return _blocked(
            "unsupported_runtime", identity, revision, config_version, dataset_revision, catalog, schema_version
        )
    warmup = book.warmup_buckets(block)
    if warmup is None or warmup < required_buckets:
        return _blocked("partial_warmup", identity, revision, config_version, dataset_revision, catalog, schema_version)
    if book.watermark_stale(block):
        return _blocked("stale_watermark", identity, revision, config_version, dataset_revision, catalog, schema_version)
    publication, reason = book.publication(identity, revision)
    if reason == "checksum_mismatch" or (publication is not None and not publication.valid()):
        return _blocked(
            "checksum_mismatch", identity, revision, config_version, dataset_revision, catalog, schema_version
        )
    if publication is None:
        return _blocked("not_published", identity, revision, config_version, dataset_revision, catalog, schema_version)
    gaps = tuple(sorted(key for key, entry in catalog.entries.items() if entry.value is None))
    span = spans_change(catalog, block, block if window_end is None else window_end)
    members = book.members(block)
    stored = {row.lifecycle_id: row for row in book.scores(block, score_version, revision)}
    active_ids = tuple(
        row.lifecycle_id for row in members if row.ended_block is None or row.ended_block > block
    )
    observed = {row.lifecycle_id: row for row in book.observations(block, active_ids)}
    actions: dict[int, set[str]] = {}
    for lifecycle_id, action in book.signals(block, active_ids):
        actions.setdefault(lifecycle_id, set()).add(action)
    built = [
        _candidate(
            member,
            block,
            stored.get(member.lifecycle_id),
            observed.get(member.lifecycle_id),
            actions.get(member.lifecycle_id),
            book,
            policy,
            score_version,
            revision,
        )
        for member in members
    ]
    _mark_deregistration_risk(built, policy)
    counts = {
        "ranked": sum(1 for row in built if row["state"] == "ranked"),
        "excluded": sum(1 for row in built if row["state"] == "excluded"),
        "unscored": sum(1 for row in built if row["state"] == "unscored"),
        "root": sum(1 for row in built if row["state"] == "root"),
        "inactive": sum(1 for row in built if row["state"] == "inactive"),
    }
    counts["alpha"] = counts["ranked"] + counts["excluded"] + counts["unscored"]
    reasons: dict[str, int] = {}
    for row in built:
        reason_code = row["eligibility_reason"]
        if reason_code:
            reasons[reason_code] = reasons.get(reason_code, 0) + 1
        if row["deregistration_risk"] is True:
            reasons["deregistration_risk"] = reasons.get("deregistration_risk", 0) + 1
    eligible = [row for row in built if row["eligible"]]
    eligible.sort(key=lambda row: (-Decimal(row["score"]), int(row["lifecycle_id"])))
    shortlist = []
    for index, row in enumerate(eligible[: policy.shortlist_cap], start=1):
        chosen = dict(row)
        chosen["shortlist_rank"] = index
        shortlist.append(chosen)
    status = "empty" if not shortlist else "ready"
    decision = {
        "block_hash": pinned.block_hash,
        "block_number": pinned.number,
        "block_time": book.block_time(block),
        "chain_settings_version": catalog.version,
        "config_version": config_version,
        "dataset_revision": dataset_revision,
        "eligibility_version": policy.version,
        "historical_mode": "historical",
        "network": network,
        "revision": revision,
        "schema_version": schema_version,
        "score_version": score_version,
        "settings_gaps": list(gaps),
        "settings_span": span,
    }
    return ResearchSnapshot(
        status,
        None,
        decision,
        counts,
        dict(sorted(reasons.items())),
        tuple(built),
        tuple(shortlist),
        "historical",
        gaps,
        span,
        "pinned",
    )


def list_ranked_candidates(snapshot: ResearchSnapshot) -> tuple[dict, ...] | ResearchSnapshot:
    """The capped eligible shortlist. A blocked snapshot is returned unchanged."""
    if snapshot.check is not None:
        return snapshot
    return snapshot.shortlist


def get_candidate_evidence(book: ResearchBook, snapshot: ResearchSnapshot, lifecycle_id: int) -> dict | ResearchSnapshot:
    """Evidence for one lifecycle on the same pin. A blocked snapshot is not a shortlist."""
    if snapshot.check is not None or snapshot.decision is None:
        return snapshot
    decision = snapshot.decision
    block = int(decision["block_number"])
    version = str(decision["score_version"])
    revision = int(decision["revision"])
    row = next((item for item in snapshot.rows if item["lifecycle_id"] == lifecycle_id), None)
    if row is None:
        return {"status": "not_in_cohort", "lifecycle_id": lifecycle_id, "decision": decision}
    return {
        "status": "ok",
        "decision": decision,
        "row": row,
        "components": list(book.components(block, version, revision, lifecycle_id)),
        "reserve_rao": row["reserve_rao"],
        "spot_rao": row["spot_rao"],
        "quotes": [_quote_dict(item) for item in book.quotes(block, lifecycle_id)],
        "flows": list(book.flows(block, lifecycle_id)),
        "whales": list(book.whales(block, lifecycle_id)),
        "quality_issues": list(book.quality_issues(lifecycle_id, block)),
        "end_reason": book.end_reason(lifecycle_id),
    }


def require_setting(catalog: ChainCatalog, key: str) -> str | None:
    """Return the value, or None when it is unknown. Callers must stop on None."""
    return catalog.known(key)


def _blocked(
    check: str,
    identity: PublicationIdentity,
    revision: int,
    config_version: str,
    dataset_revision: str | None,
    catalog: ChainCatalog,
    schema_version: str,
) -> ResearchSnapshot:
    decision = {
        "block_hash": identity.block_hash or None,
        "block_number": identity.block_number,
        "chain_settings_version": catalog.version,
        "check": check,
        "config_version": config_version,
        "dataset_revision": dataset_revision,
        "historical_mode": "historical",
        "network": identity.network,
        "revision": revision,
        "schema_version": schema_version,
        "score_version": identity.score_version,
    }
    return ResearchSnapshot("blocked", check, decision, None, {}, (), (), "historical", (), False, "pinned")


def _candidate(
    member: Membership,
    block: int,
    score: StoredScore | None,
    observation: Observation | None,
    actions: set[str] | None,
    book: ResearchBook,
    policy: EligibilityPolicy,
    score_version: str,
    revision: int,
) -> dict:
    inactive = member.ended_block is not None and member.ended_block <= block
    if inactive:
        state = "inactive"
    elif member.market_kind != "alpha_amm":
        state = "root"
    elif score is None:
        state = "unscored"
    elif score.score is None:
        state = "excluded"
    else:
        state = "ranked"
    reserve = None if observation is None else observation.reserve_rao
    spot = None if observation is None else observation.spot_rao
    reason, impact, flag_inputs = _eligibility(
        state, member, block, score, reserve, book, policy, score_version, revision
    )
    eligible = state == "ranked" and reason is None
    if state == "ranked" and reason is None and policy.deregistration_risk_excludes and flag_inputs.get("pending_flag"):
        eligible = False
        reason = "deregistration_risk"
    signal = None
    if actions:
        signal = next(iter(actions)) if len(actions) == 1 else "ambiguous"
    return {
        "deregistration_risk": None,
        "eligible": eligible,
        "eligibility_reason": reason,
        "end_block": member.ended_block,
        "end_reason": book.end_reason(member.lifecycle_id),
        "excluded_reason": None if score is None else score.excluded_reason,
        "impact": None if impact is None else format(impact, "f"),
        "lifecycle_id": member.lifecycle_id,
        "netuid": member.netuid,
        "rank": None if score is None else score.rank,
        "reserve_rao": reserve,
        "score": None if score is None or score.score is None else score.score,
        "signal": signal,
        "spot_rao": spot,
        "state": state,
        "_first_seen": member.first_seen_block,
        "_flag_inputs": flag_inputs,
    }


def _eligibility(
    state: str,
    member: Membership,
    block: int,
    score: StoredScore | None,
    reserve: str | None,
    book: ResearchBook,
    policy: EligibilityPolicy,
    score_version: str,
    revision: int,
) -> tuple[str | None, Decimal | None, dict]:
    if state in {"inactive", "root"}:
        return None, None, {}
    if state == "unscored":
        return "unscored", None, {}
    if state == "excluded":
        text = "score_excluded" if score is None or not score.excluded_reason else str(score.excluded_reason)
        return text, None, {}
    if reserve is None:
        return "missing_reserve", None, {}
    reserve_rao = int(reserve)
    if reserve_rao < policy.min_reserve_rao:
        return "below_min_reserve", None, {}
    age = block - member.first_seen_block
    if age < policy.min_age_blocks:
        return "below_min_age", None, {}
    issues = book.quality_issues(member.lifecycle_id, block)
    if issues:
        return "data_quality", None, {}
    impact = _round_trip_impact(book.quotes(block, member.lifecycle_id), policy.reference_size_rao)
    if impact is None:
        return "missing_impact", None, {}
    if impact > policy.max_round_trip_impact:
        return "round_trip_impact", impact, {}
    return None, impact, {"age": age, "spot": None}


def _round_trip_impact(quotes: tuple[QuoteView, ...], size_rao: int) -> Decimal | None:
    """Sum of entry and exit impacts at the reference size. A missing slippage stays missing."""
    buy = _exact(quotes, "tao_to_alpha", size_rao)
    sell = _exact(quotes, "alpha_to_tao", size_rao)
    if buy is None or sell is None:
        return None
    buy_impact = _impact(buy.slippage_rao, size_rao)
    sell_impact = _impact(sell.slippage_rao, size_rao)
    if buy_impact is None or sell_impact is None:
        return None
    return buy_impact + sell_impact


def _impact(slippage_rao: int | None, size_rao: int) -> Decimal | None:
    """`slippage / size`, the same rule as `app.analytics.liquidity.price_impact`.

    A missing slippage stays missing. Zero that was stored stays zero.
    """
    if slippage_rao is None or size_rao == 0:
        return None
    return Decimal(slippage_rao) / Decimal(size_rao)


def _exact(quotes: tuple[QuoteView, ...], direction: str, size_rao: int) -> QuoteView | None:
    for quote in quotes:
        if quote.direction == direction and quote.size_rao == size_rao:
            return quote
    return None


def _mark_deregistration_risk(rows: list[dict], policy: EligibilityPolicy) -> None:
    """Flag names outside immunity and near the bottom on price. NULL immunity blocks the flag."""
    if policy.immunity_blocks is None:
        for row in rows:
            row["deregistration_risk"] = None
            row.pop("_flag_inputs", None)
            row.pop("_first_seen", None)
        return
    priced = []
    for row in rows:
        if row["state"] != "ranked" or row["spot_rao"] is None:
            row["deregistration_risk"] = False
            continue
        outside = row.get("_flag_inputs", {}).get("age")
        if outside is None:
            row["deregistration_risk"] = False
            continue
        if int(outside) <= policy.immunity_blocks:
            row["deregistration_risk"] = False
            continue
        priced.append(row)
    priced.sort(key=lambda row: (int(row["spot_rao"]), int(row["lifecycle_id"])))
    near = {row["lifecycle_id"] for row in priced[: policy.near_bottom_count]}
    for row in priced:
        flagged = row["lifecycle_id"] in near
        row["deregistration_risk"] = flagged
        if flagged and policy.deregistration_risk_excludes and row["eligible"]:
            row["eligible"] = False
            row["eligibility_reason"] = "deregistration_risk"
    for row in rows:
        row.pop("_flag_inputs", None)
        row.pop("_first_seen", None)


def _quote_dict(quote: QuoteView) -> dict:
    return {
        "block_number": quote.block_number,
        "direction": quote.direction,
        "fee_rao": None if quote.fee_rao is None else str(quote.fee_rao),
        "lifecycle_id": quote.lifecycle_id,
        "output_rao": None if quote.output_rao is None else str(quote.output_rao),
        "size_rao": str(quote.size_rao),
        "slippage_rao": None if quote.slippage_rao is None else str(quote.slippage_rao),
    }
