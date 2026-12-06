"""Release gate for paper research. The agent cannot certify itself."""

from __future__ import annotations


def release_allowed(
    *,
    evaluation_stale: bool,
    ranking_decision: str | None,
    ranking_source: str | None,
    execution_enabled: bool,
) -> tuple[bool, str]:
    if execution_enabled:
        return False, "execution_enabled"
    if evaluation_stale:
        return False, "evaluation_stale"
    if ranking_source != "warehouse" or ranking_decision != "PASS":
        return False, "ranking_not_validated"
    return True, "pass"


def screen_recommendation(row: dict | None) -> str:
    """The page mark. Only a stored warehouse PASS is research_only."""
    from app.application.research_agent import recommendation_mark

    if row is None or row.get("source") != "warehouse":
        return recommendation_mark(None)
    return recommendation_mark(row.get("decision"))


def accept_late(selected_snapshot: str, result_snapshot: str) -> bool:
    """A result from another snapshot is not shown under the selected heading."""
    return selected_snapshot == result_snapshot
