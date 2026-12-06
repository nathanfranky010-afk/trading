"""Evaluation tied to the model fingerprint. A model change marks it stale."""

from __future__ import annotations

import hashlib
import json

from app.application.model_client import fingerprint, identity_changed
from app.config.settings import ResearchAgentSettings


def oracle_checksum(oracle: dict) -> str:
    text = json.dumps(oracle, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def evaluate_case(oracle: dict, actual: dict) -> dict:
    checksum = oracle_checksum(oracle)
    if actual.get("oracle_checksum") not in (None, checksum):
        return {"pass": False, "reason": "oracle_changed", "checksum": checksum}
    ok = actual.get("status") == oracle.get("status") and actual.get("recommendation") == oracle.get("recommendation")
    return {"pass": ok, "reason": None if ok else "mismatch", "checksum": checksum}


def evaluation_record(settings: ResearchAgentSettings, *, passed: bool) -> dict:
    return {
        "execution_enabled": False,
        "fingerprint": fingerprint(settings),
        "passed": passed,
        "stale": False,
    }


def mark_stale(record: dict, settings: ResearchAgentSettings) -> dict:
    current = fingerprint(settings)
    stale = identity_changed(record["fingerprint"], current)
    return {**record, "stale": stale, "fingerprint": record["fingerprint"], "current": current}


def rates(attempts: list[bool]) -> dict:
    """Single-attempt, Pass@3 and Pass^3 from three fresh attempts."""
    grouped = [attempts[index : index + 3] for index in range(0, len(attempts), 3)]
    if not grouped:
        return {"pass_at_1": 0.0, "pass_at_3": 0.0, "pass_cubed": 0.0, "tasks": 0}
    return {
        "pass_at_1": sum(1 for item in attempts if item) / len(attempts),
        "pass_at_3": sum(1 for group in grouped if any(group)) / len(grouped),
        "pass_cubed": sum(1 for group in grouped if all(group)) / len(grouped),
        "tasks": len(grouped),
    }


def compare_modes(deterministic: dict, agent: dict) -> dict:
    """Side-by-side research correctness. This is not a strategy return."""
    return {
        "agent_status": agent.get("status"),
        "deterministic_status": deterministic.get("status"),
        "execution_enabled": False,
        "fallback": "deterministic",
        "same_shortlist_text": deterministic.get("text") == agent.get("text") or agent.get("status") == "refused",
    }


def trajectory_prefix(observations: list[dict]) -> dict:
    """Freeze the state just before the next action. Replaying it must refuse a bad id."""
    return {"frozen": True, "observations": list(observations), "next": "verify"}
