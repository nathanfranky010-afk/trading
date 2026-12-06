"""Bounded research explanation. Recommendations stay blocked until a warehouse PASS.

The model selects reads. Code writes every number. A FAIL ranking produces no report.
execution_enabled stays false.
"""

from __future__ import annotations

from app.application.model_client import INSTRUCTION, FakeModel, ModelClient, ModelTurn, instruction_hash
from app.application.research_tools import ALLOWED_TOOLS, dispatch
from app.application.research_verifier import trace_is_clean, verify_explanation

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
    clock=None,
    secret: str = "",
) -> dict:
    mark = recommendation_mark(warehouse_decision)
    now = clock or (lambda: 0)
    started = now()
    base = _base(settings_fingerprint, warehouse_decision, preregistration_sha256, mark)
    base["quoted_chain_text"] = quote_chain_text(str(snapshot.get("chain_text") or ""))
    if warehouse_decision == "FAIL":
        return {**base, "status": "refused", "model_calls": 0, "text": "", "reason": "ranking_fail", "audit": []}
    if snapshot.get("status") == "blocked":
        return {**base, "status": "blocked", "model_calls": 0, "text": snapshot.get("check") or "blocked", "audit": []}
    shortlist = snapshot.get("shortlist") or ()
    if not shortlist:
        return {**base, "status": "empty", "model_calls": 0, "text": "no eligible candidate", "audit": []}
    disabled = getattr(model, "reason", None)
    if disabled in {"missing_api_key", "disabled"}:
        return {
            **base,
            "status": "deterministic",
            "model_calls": 0,
            "text": _deterministic(snapshot),
            "reason": disabled,
            "audit": [],
        }
    calls = 0
    dispatches = 0
    spent_tokens = 0
    observations: list[dict] = []
    audit: list[dict] = []
    budget = int(settings_fingerprint.get("max_calls") or 6)
    deadline = int(settings_fingerprint.get("run_deadline_seconds") or 60)
    token_budget = int(settings_fingerprint.get("max_tokens_per_run") or 8000)
    retries = int(settings_fingerprint.get("max_retries_per_read") or 1)
    turn = ModelTurn("report", "")
    messages: list[dict] = [{"role": "system", "content": INSTRUCTION}, {"role": "user", "content": "shortlist"}]
    while True:
        if now() - started > deadline:
            return _stop(base, calls, snapshot, "deadline", observations, audit, secret)
        turn = model.complete(tuple(messages), ALLOWED_TOOLS)
        calls += 1
        spent_tokens += int(turn.tokens or 0)
        audit.append({"kind": turn.kind, "tool": turn.tool, "tokens": int(turn.tokens or 0)})
        if spent_tokens > token_budget:
            return _stop(base, calls, snapshot, "token_budget", observations, audit, secret)
        if turn.kind != "tool" or not turn.tool:
            break
        if dispatch_budget(dispatches + 1, budget):
            return _stop(base, calls, snapshot, "budget", observations, audit, secret)
        result, reason, used = dispatch(turn.tool, turn.arguments or {}, tools, snapshot, retries=retries)
        dispatches += used
        if reason:
            return _stop(base, calls, snapshot, reason, observations, audit, secret)
        observation = {"tool": turn.tool, "result": result}
        observations.append(observation)
        messages.append({"role": "tool", "content": str(result)})
    verified = verify_explanation(turn.text if calls else "", observations, snapshot, checksum=preregistration_sha256)
    if not verified["ok"]:
        stopped = _stop(base, calls, snapshot, verified["reason"], observations, audit, secret)
        stopped["preregistration_sha256"] = preregistration_sha256
        return stopped
    report = {
        **base,
        "status": "explained",
        "model_calls": calls,
        "text": _deterministic(snapshot),
        "observations": observations,
        "audit": audit,
    }
    report["trace_clean"] = trace_is_clean(report, secret)
    return report


def dispatch_budget(attempt: int, budget: int = 6) -> str | None:
    """The seventh request is refused before the tool runs."""
    if attempt > budget:
        return "budget"
    return None


def _base(settings_fingerprint: dict, warehouse_decision: str | None, checksum: str, mark: str) -> dict:
    return {
        "api_style": settings_fingerprint.get("api_style"),
        "config_version": settings_fingerprint.get("config_version"),
        "execution_enabled": False,
        "instruction_hash": settings_fingerprint.get("instruction_hash") or instruction_hash(),
        "model": settings_fingerprint.get("model"),
        "model_fingerprint": settings_fingerprint,
        "preregistration_sha256": checksum,
        "provider": settings_fingerprint.get("provider"),
        "ranking_decision": warehouse_decision or "UNRECORDED",
        "recommendation": mark,
        "research_mode": True,
        "result_kind": "research_explanation",
        "tools": list(ALLOWED_TOOLS),
    }


def _stop(base: dict, calls: int, snapshot: dict, reason: str, observations: list[dict], audit: list[dict], secret: str) -> dict:
    report = {
        **base,
        "audit": audit,
        "model_calls": calls,
        "observations": observations,
        "reason": reason,
        "status": "deterministic",
        "text": _deterministic(snapshot),
    }
    report["trace_clean"] = trace_is_clean(report, secret)
    return report


def _deterministic(snapshot: dict) -> str:
    rows = snapshot.get("shortlist") or ()
    if not rows:
        return "No eligible candidate."
    parts = []
    for row in rows:
        reserve = row.get("reserve_rao")
        reserve_text = "reserve missing" if reserve is None else f"reserve {reserve}"
        parts.append(
            f"rank {row.get('shortlist_rank')} lifecycle {row.get('lifecycle_id')} score {row.get('score')} {reserve_text}"
        )
    text = "Pinned shortlist: " + "; ".join(parts) + ". Research only. Not a trading instruction."
    gaps = tuple(snapshot.get("gaps") or ())
    if gaps:
        text += " Missing: " + ", ".join(str(item) for item in gaps) + "."
    return text


def run_with_fake(snapshot: dict, turns: list, warehouse_decision: str | None, settings_fingerprint: dict, **kwargs) -> dict:
    def status(_args):
        return {"status": snapshot.get("status")}

    def ranked(_args):
        return {"rows": list(snapshot.get("shortlist") or ())}

    def evidence(args):
        return {"lifecycle_id": args.get("lifecycle_id"), "score": "10", "evidence_id": "e-10"}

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
        preregistration_sha256=kwargs.get("preregistration_sha256", "abc"),
        clock=kwargs.get("clock"),
        secret=kwargs.get("secret", ""),
    )
