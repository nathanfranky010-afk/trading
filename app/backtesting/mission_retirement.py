"""Exclusive recorder tables for Missions 21, 24, and 25.

Shared research and backtest tables are not in this list. CollectionJob 109
is not in this list. The decision date is 6 December 2026 (America/New_York).
"""

from __future__ import annotations

EXCLUSIVE_TABLES = (
    "research_campaigns",
    "research_hypothesis_registries",
    "research_workflows",
    "research_budgets",
    "research_experiments",
    "research_statistics",
    "research_priorities",
    "research_candidates",
    "research_champions",
    "research_reproductions",
    "research_promotions",
    "research_recoveries",
    "agent_contracts",
    "agent_coordinators",
    "agent_provenance",
    "agent_research",
    "agent_validations",
    "agent_adversarial",
    "agent_risk_reviews",
    "agent_aggregations",
    "agent_decisions",
    "agent_permissions",
    "agent_reproductions",
    "agent_reliability",
    "qa_contracts",
    "qa_benchmarks",
    "qa_evidence",
    "qa_statistics",
    "qa_independence",
    "qa_reliability",
    "qa_security",
    "qa_drift",
    "qa_packages",
    "qa_lifecycles",
    "qa_incidents",
    "qa_governance",
)

SHARED_TABLES = (
    "research_datasets",
    "research_hypotheses",
    "research_approvals",
    "backtest_runs",
    "backtest_validation_folds",
    "backtest_optimization_trials",
    "certification_results",
    "promotion_requests",
)


def exclusive_models() -> tuple[type, ...]:
    import app.database.models.btbs as btbs

    by_name: dict[str, type] = {}
    for cls in vars(btbs).values():
        table = getattr(cls, "__tablename__", None)
        if table in EXCLUSIVE_TABLES:
            by_name[str(table)] = cls
    missing = [name for name in EXCLUSIVE_TABLES if name not in by_name]
    if missing:
        raise RuntimeError(f"missing models for {', '.join(missing)}")
    return tuple(by_name[name] for name in EXCLUSIVE_TABLES)
