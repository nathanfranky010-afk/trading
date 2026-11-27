"""Point-in-time Alpha cohort from stored rows. No web framework and no database driver."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

STATE_ORDER = {"ranked": 0, "excluded": 1, "unscored": 2, "root": 3, "inactive": 4}


@dataclass(frozen=True)
class BlockPin:
    number: int
    block_hash: str | None


@dataclass(frozen=True)
class Membership:
    lifecycle_id: int
    netuid: int
    market_kind: str
    first_seen_block: int
    ended_block: int | None


@dataclass(frozen=True)
class StoredScore:
    lifecycle_id: int
    score: str | None
    rank: int | None
    excluded_reason: str | None


@dataclass(frozen=True)
class Observation:
    lifecycle_id: int
    reserve_rao: str | None
    spot_rao: str | None


class MarketScreenReader(Protocol):
    def block(self, number: int) -> BlockPin | None:
        """The stored block, or None when that height is absent."""

    def members(self, block: int) -> tuple[Membership, ...]:
        """Lifecycles already seen at `block`, including ended and root rows."""

    def scores(self, block: int, version: str) -> tuple[StoredScore, ...]:
        """Scores stored for this exact block and version. Later blocks are not included."""

    def observations(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[Observation, ...]:
        """Pool reserve and spot at this block only."""

    def signals(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[tuple[int, str], ...]:
        """Stored signal actions at this block. Empty when none were stored."""


@dataclass(frozen=True)
class MarketScreen:
    status: str
    decision: dict | None = None
    counts: dict | None = None
    rows: tuple[dict, ...] = ()
    next_cursor: str | None = None


def market_screen(
    reader: MarketScreenReader,
    *,
    block: int,
    version: str,
    allowed_versions: frozenset[str],
    block_hash: str | None = None,
    limit: int = 100,
    cursor: str | None = None,
    network: str = "finney",
) -> MarketScreen:
    if version not in allowed_versions:
        return MarketScreen("unsupported_version")
    if limit < 1:
        return MarketScreen("invalid_limit")
    pinned = reader.block(block)
    if pinned is None:
        return MarketScreen("block_not_stored")
    if block_hash is not None and pinned.block_hash != block_hash:
        return MarketScreen("hash_mismatch")
    after = _cursor(cursor)
    if cursor is not None and after is None:
        return MarketScreen("invalid_cursor")
    members = reader.members(block)
    stored = {row.lifecycle_id: row for row in reader.scores(block, version)}
    active_ids = tuple(
        row.lifecycle_id
        for row in members
        if row.ended_block is None or row.ended_block > block
    )
    observed = {row.lifecycle_id: row for row in reader.observations(block, active_ids)}
    actions: dict[int, set[str]] = {}
    for lifecycle_id, action in reader.signals(block, active_ids):
        actions.setdefault(lifecycle_id, set()).add(action)
    built = tuple(
        _row(member, block, stored.get(member.lifecycle_id), observed.get(member.lifecycle_id), actions.get(member.lifecycle_id))
        for member in members
    )
    ordered = tuple(sorted(built, key=_sort_key))
    counts = {name: sum(1 for row in ordered if row["state"] == name) for name in STATE_ORDER}
    counts["alpha"] = counts["ranked"] + counts["excluded"] + counts["unscored"]
    page = ordered if after is None else tuple(row for row in ordered if _sort_key(row) > after)
    shown = page[:limit]
    nxt = _encode(_sort_key(shown[-1])) if len(page) > limit else None
    return MarketScreen(
        "ok",
        {
            "network": network,
            "block_number": pinned.number,
            "block_hash": pinned.block_hash,
            "score_version": version,
        },
        counts,
        shown,
        nxt,
    )


def _row(
    member: Membership,
    block: int,
    score: StoredScore | None,
    observation: Observation | None,
    actions: set[str] | None,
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
    missing: list[str] = []
    reserve = None if observation is None else observation.reserve_rao
    spot = None if observation is None else observation.spot_rao
    if reserve is None:
        missing.append("reserve")
    if spot is None:
        missing.append("spot")
    if state == "unscored":
        missing.append("score")
    if not actions:
        signal = None
        if state == "ranked":
            missing.append("signal")
    elif len(actions) == 1:
        signal = next(iter(actions))
    else:
        signal = "ambiguous"
    return {
        "lifecycle_id": member.lifecycle_id,
        "netuid": member.netuid,
        "state": state,
        "rank": None if score is None else score.rank,
        "score": None if score is None else score.score,
        "excluded_reason": None if score is None else score.excluded_reason,
        "reserve_rao": reserve,
        "spot_rao": spot,
        "missing": missing,
        "signal": signal,
    }


def _sort_key(row: dict) -> tuple[int, int, int]:
    rank = row["rank"]
    return (STATE_ORDER[row["state"]], 10**9 if rank is None else int(rank), int(row["lifecycle_id"]))


def _encode(key: tuple[int, int, int]) -> str:
    rank = "" if key[1] == 10**9 else str(key[1])
    return f"{key[0]}:{rank}:{key[2]}"


def _cursor(value: str | None) -> tuple[int, int, int] | None:
    if value is None:
        return None
    parts = value.split(":")
    if len(parts) != 3:
        return None
    try:
        state = int(parts[0])
        rank = 10**9 if parts[1] == "" else int(parts[1])
        lifecycle_id = int(parts[2])
    except ValueError:
        return None
    if state not in STATE_ORDER.values() or lifecycle_id < 1 or rank < 1:
        return None
    return (state, rank, lifecycle_id)
