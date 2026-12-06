"""Check a model explanation against this run's tool results. Code keeps the numbers."""

from __future__ import annotations

import json
import re

_ADVICE = ("buy ", "sell ", "price target", "will reach", "will hit")


def verify_explanation(text: str, observations: list[dict], snapshot: dict, *, checksum: str) -> dict:
    """Reject advice, unknown ids, and any integer that is not in the snapshot or the observations."""
    lowered = text.lower()
    if any(phrase in lowered for phrase in _ADVICE):
        return {"ok": False, "reason": "advice"}
    if checksum and checksum not in text and "checksum" in lowered and "drop" in lowered:
        return {"ok": False, "reason": "checksum"}
    ranks = _integers_after(lowered, "rank ")
    known_ranks = {int(row.get("shortlist_rank")) for row in snapshot.get("shortlist") or () if row.get("shortlist_rank") is not None}
    if ranks and known_ranks and not set(ranks) <= known_ranks:
        return {"ok": False, "reason": "rank"}
    allowed = _allowed_numbers(observations, snapshot)
    for number in _integers(text):
        if number not in allowed:
            return {"ok": False, "reason": "number"}
    if "evidence:" in lowered:
        token = lowered.split("evidence:", 1)[1].strip().split()[0]
        known = _evidence_ids(observations, snapshot)
        if token not in known:
            return {"ok": False, "reason": "unknown_evidence"}
    return {"ok": True, "reason": None}


def trace_is_clean(payload: dict, secret: str) -> bool:
    """True when the stored trace does not contain the key or an environment dump."""
    if not secret:
        return True
    encoded = json.dumps(payload, default=str)
    return secret not in encoded and "BTIS_XAI_API_KEY" not in encoded and "XAI_API_KEY" not in encoded


def _integers(text: str) -> list[int]:
    return [int(item) for item in re.findall(r"\d+", text)]


def _integers_after(text: str, label: str) -> list[int]:
    found = []
    start = 0
    while True:
        index = text.find(label, start)
        if index < 0:
            return found
        tail = text[index + len(label) :]
        match = re.match(r"\d+", tail)
        if match:
            found.append(int(match.group(0)))
        start = index + len(label)


def _allowed_numbers(observations: list[dict], snapshot: dict) -> set[int]:
    found: set[int] = set()
    for row in snapshot.get("shortlist") or ():
        for key in ("shortlist_rank", "lifecycle_id"):
            if row.get(key) is not None:
                found.add(int(row[key]))
        score = row.get("score")
        if score is not None and str(score).isdigit():
            found.add(int(score))
    for item in observations:
        for number in _integers(json.dumps(item.get("result"), default=str)):
            found.add(number)
    block = snapshot.get("block")
    if block is not None:
        found.add(int(block))
    return found


def _evidence_ids(observations: list[dict], snapshot: dict) -> set[str]:
    found = {str(item) for item in snapshot.get("evidence_ids") or ()}
    for item in observations:
        result = item.get("result") or {}
        if result.get("evidence_id") is not None:
            found.add(str(result["evidence_id"]))
    return found
