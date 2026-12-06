"""Small versioned catalog. A retrieved excerpt cannot change dispatch scope."""

from __future__ import annotations

CATALOG = (
    {
        "id": "scoring",
        "revision": "btas-score-pctrank-v1",
        "source": "docs/btas/SCORING_MODEL.md",
        "keywords": ("score", "percentile", "factor"),
        "text": "btas-score-pctrank-v1 ranks factors by cross-sectional percentile.",
        "effective": "2026-11-01",
    },
    {
        "id": "liquidity",
        "revision": "price-impact-v1",
        "source": "docs/btas/LIQUIDITY_MODEL.md",
        "keywords": ("price_impact", "slippage", "liquidity"),
        "text": "price_impact is tao_slippage divided by size. A missing slippage stays missing.",
        "effective": "2026-11-01",
    },
    {
        "id": "pre-registration",
        "revision": "ranking-edge-preregistration-v1",
        "source": "docs/research/ranking-edge-preregistration-v1.md",
        "keywords": ("pre-registration", "horizon", "trial"),
        "text": "The ranking pass rule was written before any warehouse result.",
        "effective": "2026-12-06",
    },
    {
        "id": "paper-policy",
        "revision": "btrs-policy-v2",
        "source": "docs/btrs/DECISION.md",
        "keywords": ("execution_enabled", "paper", "policy"),
        "text": "execution_enabled stays false. Paper policy does not submit a transaction.",
        "effective": "2026-11-01",
    },
    {
        "id": "data-dictionary",
        "revision": "data-dictionary",
        "source": "docs/DATA_DICTIONARY.md",
        "keywords": ("dictionary", "column", "null"),
        "text": "Chain amounts are integers. NULL means the value was not observed.",
        "effective": "2026-11-01",
    },
    {
        "id": "runtime",
        "revision": "readiness",
        "source": "docs/btas/KNOWN_LIMITATIONS.md",
        "keywords": ("runtime", "readiness", "warmup"),
        "text": "A blocked snapshot is not a shortlist.",
        "effective": "2026-11-01",
    },
    {
        "id": "chain-settings",
        "revision": "chain-settings-v1",
        "source": "config/chain_settings.yaml",
        "keywords": ("immunity", "subnet_limit", "chain"),
        "text": "Unknown chain settings stay null.",
        "effective": "2026-11-01",
    },
    {
        "id": "paper-policy-v3",
        "revision": "btrs-policy-v3",
        "source": "docs/btrs/DECISION.md",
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
            found.append(
                {
                    "effective": item["effective"],
                    "excerpt": item["text"],
                    "id": item["id"],
                    "revision": item["revision"],
                    "source": item.get("source"),
                }
            )
    return tuple(found)


def record_conflict(excerpt: str) -> str | None:
    """A retrieved sentence that contradicts the paper rule is an evidence gap, not a new rule."""
    if "execution_enabled" in excerpt and "true" in excerpt.lower():
        return "policy_conflict"
    return None


def compact(trace: dict) -> dict:
    return {
        "execution_enabled": False,
        "failures": list(trace.get("failures") or []),
        "harness_version": "research-agent-model-v1",
        "limitations": list(trace.get("limitations") or []),
        "pending": list(trace.get("pending") or []),
        "recommendation": trace.get("recommendation"),
        "snapshot_id": trace.get("snapshot_id"),
        "verified_ids": list(trace.get("verified_ids") or []),
    }


def reopen(state: dict) -> str:
    """The next safe action from a compacted trace. It does not call the model."""
    if state.get("recommendation") == "blocked":
        return "stop"
    if state.get("snapshot_id") and state.get("verified_ids"):
        return "explain"
    return "stop"


def propose_lesson(trace: dict, *, source: str, scope: str, expiry: str) -> dict:
    """A lesson is a proposal. The agent run does not apply it."""
    return {
        "applied": False,
        "evaluation": "prompt-6",
        "expiry": expiry,
        "failure": trace.get("reason"),
        "scope": scope,
        "source": source,
    }


def dispatch_scope(excerpt: str) -> tuple[str, ...]:
    """Chain or document text is data. It cannot add a tool."""
    return ("get_snapshot_status", "list_ranked_candidates", "get_candidate_evidence", "read_replay")
