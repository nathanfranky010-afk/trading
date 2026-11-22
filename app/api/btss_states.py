"""Labels for stored strategy decisions. A missing reason stays missing."""

from __future__ import annotations

RESEARCH = "research_signal"
NO_OPPORTUNITY = "no_opportunity"
INSUFFICIENT = "insufficient_history"
MISSING = "missing_dependency"
UNAPPROVED = "unapproved"
STALE = "stale"
BLOCKED = "blocked"

STATE_ORDER = (RESEARCH, NO_OPPORTUNITY, INSUFFICIENT, MISSING, UNAPPROVED, STALE, BLOCKED)

STATE_LABELS = {
    RESEARCH: "Research signal",
    NO_OPPORTUNITY: "No qualifying opportunity",
    INSUFFICIENT: "Insufficient history",
    MISSING: "Missing analytics dependency",
    UNAPPROVED: "Unapproved method",
    STALE: "Stale input",
    BLOCKED: "Blocked",
}


def classify(action: str, reason: str | None) -> str:
    """Map one stored action and its first reason to a page state."""
    if action in {"BUY", "HOLD", "REDUCE", "SELL"}:
        return RESEARCH
    if action == "NO_SIGNAL":
        return NO_OPPORTUNITY
    if reason == "data_gate":
        return UNAPPROVED
    if reason == "stale":
        return STALE
    if reason in {"short_history", "warmup"} or reason == "missing:close":
        return INSUFFICIENT
    if reason == "regime" or reason == "quote" or reason == "reconcile" or (reason or "").startswith("missing:"):
        return MISSING
    return BLOCKED


def first_reason(reasons: list[str] | None) -> str | None:
    if not reasons:
        return None
    return reasons[0]
