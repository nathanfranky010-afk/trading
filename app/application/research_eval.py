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
