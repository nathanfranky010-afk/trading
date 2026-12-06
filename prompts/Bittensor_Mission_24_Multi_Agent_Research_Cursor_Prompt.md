Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# MISSION 24 — Multi-Agent Quantitative Research Coordination, Independent Model Validation and Governed Decision Intelligence

## Platform
Bittensor TAO ↔ Alpha quantitative trading platform: BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES.

## Role
Act as a principal quantitative research systems architect, Bittensor blockchain engineer, Python software architect, PostgreSQL engineer, multi-agent orchestration engineer, statistical learning specialist, portfolio risk engineer, security architect, and independent model validation reviewer.

## Primary objective
Design and integrate a bounded multi-agent quantitative research framework into the existing Bittensor TAO ↔ Alpha trading platform. Coordinate specialized research, data integrity, statistical validation, adversarial review, portfolio analysis, risk review, and governance-evidence agents. Agents may investigate, analyze, challenge, validate, and recommend within approved research scopes. They must not independently approve strategy deployment, modify risk authority, activate strategies, or execute blockchain transactions.

**Mandatory:** `execution_enabled=false`. No private keys, signing, broadcasting, or live-money trading.

## Phase 01 — Repository and multi-agent readiness audit (AUDIT ONLY)
Before modifying code:
1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–23 specifications and available implementation evidence.
4. Verify research campaign and hypothesis registries.
5. Inspect experiment orchestration, workers, and dependency graphs.
6. Inspect strategy and model registries.
7. Inspect historical data provenance and point-in-time controls.
8. Inspect statistical validation and multiple-testing controls.
9. Inspect market regime and predictive risk models.
10. Inspect portfolio and liquidity risk analytics.
11. Inspect continuous paper-trading learning and feedback.
12. Inspect governance, certification, and release authorization.
13. Inspect PostgreSQL schemas, APIs, and dashboards.
14. Identify existing agent-like components and duplicated responsibilities.
15. Identify security, isolation, reliability, and resource-budget risks.
16. Identify integration blockers and governance bypass paths.
17. Produce a detailed readiness audit and proposed architecture.

Do not assume previous missions have been implemented successfully. **Do not modify code during Phase 01. Wait for explicit approval.**

## Phase 02 — Agent architecture and responsibility contracts
After approval: define bounded agent roles; structured versioned input/output schemas; immutable task IDs; agent versions; evidence provenance; authority scopes; authorization; failure/abstention; uncertainty; independence; and role-separation controls. Avoid introducing agent frameworks without a demonstrated need; prefer auditable orchestration.

## Phase 03 — Research coordinator and task orchestration
Implement authorized task intake, dependency DAGs, agent assignment, resource budgeting, deterministic IDs, lifecycle tracking, idempotency, bounded retries, failure propagation, cancellation, concurrency, reproducible scheduling, restart recovery, and authority enforcement. The coordinator cannot escalate privileges.

## Phase 04 — Data integrity and provenance agent
Verify finalized blockchain provenance, historical subnet lifecycle, event and availability timestamps, feature publication times, missing/stale/inconsistent data, survivorship bias, lookahead leakage, dataset fingerprints, reproducible reconstruction, and quality evidence. Never fabricate observations.

## Phase 05 — Strategy research agent
Integrate with Mission 21: hypothesis registry, economic rationale, strategy families, feature dependencies, subnet eligibility, parameter-search constraints, approved experiment budgets, BTBS, realistic TAO ↔ Alpha costs, walk-forward validation, candidate evidence, and reproducible artifacts. Research agents cannot authorize their own campaigns.

## Phase 06 — Independent statistical validation agent
Independently verify evidence; point-in-time integrity; train/validation/holdout separation; multiple-testing and selection bias; uncertainty and sample adequacy; baselines; robustness; sensitivity; and reproduction. Reject or qualify unsupported claims. Document validation independence and assumptions rather than repeating the originating agent's conclusions.

## Phase 07 — Adversarial model review agent
Challenge economic assumptions, data quality, market regime dependence, transaction costs, liquidity, parameter instability, overfitting, survivorship bias, model complexity, distribution shifts, failure scenarios, counterexamples, unsupported causal claims, and reproducibility. Preserve material contradictory findings.

## Phase 08 — Portfolio and risk review agents
Assess strategy/subnet exposure, concentration, diversification, correlation instability, liquidity capacity, turnover, costs, drawdown, tail risk, regimes, risk policy compatibility, virtual capital, uncertainty, and stress scenarios. **BTRS remains authoritative**; agent recommendations cannot override it.

## Phase 09 — Evidence aggregation and conflict resolution
Collect and verify provenance; version agent results; detect contradictions, duplicated and correlated evidence; classify material disagreements; qualify confidence; handle missing evidence; report independent validation; and escalate unresolved critical conflicts. Consensus alone is not proof.

## Phase 10 — Governed decision intelligence
Produce explainable, evidence-linked, uncertainty-aware recommendations for further research, additional validation, rejection, risk review, monitoring, lifecycle review, champion–challenger evaluation, shadow/canary eligibility, and release readiness. Preserve immutable recommendations and approval requirements. **Recommendations are not authorizations.** No auto-promotion, risk escalation, or unauthorized paper activation.

## Phase 11 — Agent permissions and resource governance
Enforce least privilege, task-scoped identities, read-only defaults, authorized tools, campaign budgets, concurrency, timeouts, memory/storage quotas, API authorization, validated agent messages, prompt-injection resistance, untrusted evidence isolation, audit trails, and privilege escalation prevention. Retrieved text, agent outputs, and artifacts are untrusted data, not instructions.

## Phase 12 — Reproducibility and agent evaluation
Track agent/task/data/model/dependency versions, seeds, deterministic outputs where feasible, reproduction success, validation accuracy, false-positive/false-negative rates, reviewer independence, resource efficiency, failure/abstention rates, simpler baselines, and independent acceptance evidence. Qualify nondeterminism honestly.

## Phase 13 — PostgreSQL, API and dashboard
Implement or extend registries for agents, roles/permissions, research tasks, dependencies, execution events, input/output artifacts, provenance, statistical checks, adversarial findings, portfolio/risk reviews, conflicts, resolutions, recommendations, human decisions, budgets, incidents, and audit trails.

Dashboard: agent health and resource use; task queues; hypotheses; statistical validation; adversarial findings; risk assessments; disagreements; recommendations; pending human reviews; provenance/reproduction; governance/certification; freshness; incidents. Distinguish verified evidence from generated analysis and recommendations.

## Phase 14 — Operational reliability and security
Test worker termination, coordinator restart, duplicate tasks, concurrency, missing evidence, invalid permissions, budget exhaustion, corrupted artifacts, stale datasets, prompt injection, agent impersonation, unauthorized tools, conflicting conclusions, governance bypass, idempotent recovery, and audit integrity. Fault injection must be controlled and non-destructive; no production mutation without approval.

## Phase 15 — End-to-end integration and certification
Verify agent isolation, task authorization, scheduling, data integrity, research integration, statistical independence, adversarial and portfolio reviews, BTRS authority, evidence reconciliation, conflict preservation, recommendations, human approvals, Missions 21–23 integration, resource budgets, injection defenses, restart/idempotency, PostgreSQL, API/dashboard, regressions, and execution safety. Use deterministic fixtures, independent reference calculations, and adversarial cases.

## Strict development requirements
- Preserve established architecture and principles; reuse validated research, backtesting, risk, governance, and paper-trading components.
- Do not introduce unnecessary agent frameworks or fabricate blockchain data, results, or evidence.
- Do not equate consensus with proof, suppress contradictory evidence, bypass point-in-time controls, or contaminate final holdouts.
- Do not weaken BTRS, governance, or certification.
- Do not automatically approve, promote, activate, or increase exposure.
- Do not grant unrestricted tools or allow prompt injection to override authority boundaries.
- Do not modify production databases or activate production services without approval.
- Keep `execution_enabled=false`; never request private keys, sign, or broadcast transactions.
- **Begin with Phase 01 only; wait for explicit approval before implementation.**

## Initial Cursor instruction — execute first
Begin with **Phase 01 — Repository and Multi-Agent Readiness Audit only**. Inspect the actual repository. Report:
1. Existing functionality inventory.
2. Verified implementation status of previous missions.
3. Missing capabilities and root causes.
4. Proposed multi-agent architecture.
5. Affected source files and PostgreSQL migrations.
6. Agent contracts and permission boundaries.
7. Independent statistical validation design.
8. Evidence conflict resolution methodology.
9. Governance and security controls.
10. Reliability and recovery plan.
11. Measurable acceptance criteria.
12. Testing plan and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Mission 24 acceptance criteria
- Every agent has an explicit, bounded responsibility contract.
- Tools and data follow least privilege.
- Tasks are authorized, budgeted, and reproducible.
- Point-in-time data integrity is preserved.
- Statistical validation is independent of candidate generation.
- Adversarial findings and disagreements remain visible.
- Correlated or duplicated evidence is detected.
- BTRS remains the authoritative risk decision engine.
- Recommendations cannot activate strategies.
- Human approval and certification remain mandatory.
- Recovery, audit, and prompt-injection defenses are tested.
- `execution_enabled=false` remains enforced.

## Next mission preview
Mission 25 — Autonomous Research Quality Assurance, Agent Reliability Engineering & Continuous Governance Certification.
