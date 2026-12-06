"""Allowlisted reads for one pinned snapshot. No tool writes or runs a simulation."""

from __future__ import annotations

ALLOWED_TOOLS = ("get_snapshot_status", "list_ranked_candidates", "get_candidate_evidence", "read_replay")


class TransientRead(RuntimeError):
    """A read that may be tried once more."""


class TimeoutRead(TimeoutError):
    """The read did not finish inside its budget."""


def validate_dispatch(tool: str, arguments: dict, snapshot: dict) -> str | None:
    """Reject a call before it runs. None means the arguments are in scope."""
    if tool not in ALLOWED_TOOLS:
        return "unauthorized_tool"
    if tool != "get_candidate_evidence":
        return None
    ids = {int(row["lifecycle_id"]) for row in snapshot.get("shortlist") or ()}
    lifecycle = arguments.get("lifecycle_id")
    if lifecycle is None or int(lifecycle) not in ids:
        return "wrong_lifecycle"
    block = arguments.get("block")
    if block is not None and int(block) > int(snapshot.get("block") or 0):
        return "stale_observation"
    netuid = arguments.get("netuid")
    if netuid is not None and int(netuid) in {int(item) for item in snapshot.get("reused_netuids") or ()}:
        return "reused_netuid"
    return None


def dispatch(tool: str, arguments: dict, tools: dict, snapshot: dict, *, retries: int) -> tuple[dict, str | None, int]:
    """Run one read. A transient error is tried once. The retry counts."""
    reason = validate_dispatch(tool, arguments, snapshot)
    if reason:
        return {}, reason, 0
    try:
        return tools[tool](arguments), None, 1
    except TransientRead:
        if retries < 1:
            return {}, "transient", 1
        try:
            return tools[tool](arguments), None, 2
        except TransientRead:
            return {}, "transient", 2
    except TimeoutRead:
        return {}, "timeout", 1
