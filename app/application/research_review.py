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
