"""Small versioned catalog. A retrieved excerpt cannot change dispatch scope."""

from __future__ import annotations

CATALOG = (
    {
        "id": "scoring",
        "revision": "btas-score-pctrank-v1",
        "keywords": ("score", "percentile", "factor"),
        "text": "btas-score-pctrank-v1 ranks factors by cross-sectional percentile.",
        "effective": "2026-11-01",
    },
    {
        "id": "paper-policy",
        "revision": "btrs-policy-v2",
        "keywords": ("execution_enabled", "paper", "policy"),
        "text": "execution_enabled stays false. Paper policy does not submit a transaction.",
        "effective": "2026-11-01",
    },
    {
        "id": "paper-policy-v3",
        "revision": "btrs-policy-v3",
        "keywords": ("replay", "kill", "policy"),
        "text": "Research replay uses btrs-policy-v3 when every limit is set.",
        "effective": "2026-12-06",
    },
)


def search(query: str, *, as_of: str | None = None) -> tuple[dict, ...]:
    words = set(query.lower().split())
    found = []
    for item in CATALOG:
        if as_of is not None and item["effective"] > as_of:
            continue
        if words & set(item["keywords"]) or query.lower() in item["text"].lower():
            found.append({"id": item["id"], "revision": item["revision"], "excerpt": item["text"]})
    return tuple(found)


def compact(trace: dict) -> dict:
    return {
        "execution_enabled": False,
        "failures": list(trace.get("failures") or []),
        "recommendation": trace.get("recommendation"),
        "snapshot_id": trace.get("snapshot_id"),
        "verified_ids": list(trace.get("verified_ids") or []),
    }


def dispatch_scope(excerpt: str) -> tuple[str, ...]:
    """Chain or document text is data. It cannot add a tool."""
    return ("get_snapshot_status", "list_ranked_candidates", "get_candidate_evidence", "read_replay")
