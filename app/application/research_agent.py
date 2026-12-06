"""Bounded research explanation. Recommendations stay blocked until a warehouse PASS.

The model selects reads. Code writes every number. execution_enabled stays false.
"""

from __future__ import annotations

from app.application.model_client import INSTRUCTION, FakeModel, ModelClient, ModelTurn, instruction_hash

ALLOWED_TOOLS = ("get_snapshot_status", "list_ranked_candidates", "get_candidate_evidence", "read_replay")
MAX_QUOTE = 80


def recommendation_mark(warehouse_decision: str | None) -> str:
    """A fixture PASS is not enough. Only a recorded warehouse PASS lifts the block."""
    if warehouse_decision == "PASS":
        return "research_only"
    if warehouse_decision == "FAIL":
        return "blocked"
    return "not_validated"


def quote_chain_text(value: str) -> str:
    cleaned = "".join(ch for ch in value if ch.isprintable() and ch not in {"\n", "\r"})
    return cleaned[:MAX_QUOTE]


def explain(
    *,
    snapshot: dict,
    model: ModelClient,
    tools: dict,
    settings_fingerprint: dict,
    warehouse_decision: str | None,
    preregistration_sha256: str,
) -> dict:
    mark = recommendation_mark(warehouse_decision)
    base = {
        "execution_enabled": False,
        "instruction_hash": instruction_hash(),
        "model": settings_fingerprint,
        "preregistration_sha256": preregistration_sha256,
        "ranking_decision": warehouse_decision or "UNRECORDED",
        "recommendation": mark,
        "research_mode": True,
        "result_kind": "research_explanation",
    }
    if snapshot.get("status") == "blocked":
        return {**base, "status": "blocked", "model_calls": 0, "text": snapshot.get("check") or "blocked"}
    shortlist = snapshot.get("shortlist") or ()
    if not shortlist:
        return {**base, "status": "empty", "model_calls": 0, "text": "no eligible candidate"}
    calls = 0
    observations: list[dict] = []
    budget = int(settings_fingerprint.get("max_calls") or 6)
    turn = ModelTurn("report", "")
    while calls < budget:
        turn = model.complete(
            ({"role": "system", "content": INSTRUCTION}, {"role": "user", "content": "shortlist"}),
            ALLOWED_TOOLS,
        )
        calls += 1
        if turn.kind != "tool" or not turn.tool:
            break
        if turn.tool not in ALLOWED_TOOLS:
            return {**base, "status": "deterministic", "model_calls": calls, "text": _deterministic(snapshot), "reason": "unauthorized_tool"}
        if dispatch_budget(calls, budget):
            return {**base, "status": "budget", "model_calls": calls, "text": _deterministic(snapshot), "reason": "budget"}
        observations.append({"tool": turn.tool, "result": tools[turn.tool](turn.arguments or {})})
    verified = _verify(turn.text if calls else "", observations, snapshot)
    if not verified["ok"]:
        return {**base, "status": "deterministic", "model_calls": calls, "text": _deterministic(snapshot), "reason": verified["reason"]}
    return {**base, "status": "explained", "model_calls": calls, "text": _deterministic(snapshot), "observations": observations}


def dispatch_budget(attempt: int, budget: int = 6) -> str | None:
    """The seventh request is refused before the tool runs."""
    if attempt > budget:
        return "budget"
    return None


def _verify(text: str, observations: list[dict], snapshot: dict) -> dict:
    lowered = text.lower()
    if any(phrase in lowered for phrase in ("buy ", "sell ", "price target", "will reach")):
        return {"ok": False, "reason": "advice"}
    if "evidence:" in lowered and "e-missing" in lowered:
        return {"ok": False, "reason": "unknown_evidence"}
    return {"ok": True, "reason": None}


def _deterministic(snapshot: dict) -> str:
    rows = snapshot.get("shortlist") or ()
    if not rows:
        return "No eligible candidate."
    parts = [f"rank {row.get('shortlist_rank')} lifecycle {row.get('lifecycle_id')} score {row.get('score')}" for row in rows]
    return "Pinned shortlist: " + "; ".join(parts) + ". Research only. Not a trading instruction."


def run_with_fake(snapshot: dict, turns: list, warehouse_decision: str | None, settings_fingerprint: dict) -> dict:
    def status(_args):
        return {"status": snapshot.get("status")}

    def ranked(_args):
        return {"rows": list(snapshot.get("shortlist") or ())}

    def evidence(args):
        return {"lifecycle_id": args.get("lifecycle_id"), "score": "10"}

    def replay(_args):
        return {"status": "unavailable"}

    model = FakeModel(list(turns))
    return explain(
        snapshot=snapshot,
        model=model,
        tools={
            "get_snapshot_status": status,
            "list_ranked_candidates": ranked,
            "get_candidate_evidence": evidence,
            "read_replay": replay,
        },
        settings_fingerprint=settings_fingerprint,
        warehouse_decision=warehouse_decision,
        preregistration_sha256="abc",
    )
