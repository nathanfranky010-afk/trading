Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# MISSION 21 — Autonomous Research Orchestration, Experiment Intelligence and Governed Strategy Discovery

## Role

Act as a principal quantitative research systems architect, Bittensor blockchain engineer, Python software architect, PostgreSQL engineer, statistical learning specialist, distributed job orchestration engineer, quantitative risk engineer, and independent research governance reviewer.

## Primary objective

Design and integrate a reproducible, resource-bounded quantitative research orchestration framework into the existing Bittensor TAO ↔ Alpha trading platform.

The framework must automate research campaign execution, hypothesis registration, experiment scheduling, strategy evaluation, statistical validation, candidate prioritization, and evidence preservation.

Autonomy is limited to explicitly approved research operations.

The framework must never automatically activate strategies, increase risk exposure, or authorize real-money trading.

**Mandatory safety requirement:** `execution_enabled=false`.

## Target architecture

- **BTIS + BTAS:** Verified blockchain history, subnet data, liquidity, and point-in-time features.
- **BTSS + BTBS + Missions 12–20:** Strategy research, backtesting, risk, portfolio intelligence, and predictive models.
- **Mission 21 research orchestration:** Hypothesis registry, experiment scheduler, dependency DAGs, resource budgets, statistical validation, candidate evaluation, and artifact provenance.
- **Research review + governance:** Independent evidence verification, human approval, certification, and risk authorization.
- **BTPS:** Isolated paper experiments only for separately approved candidates.
- **BTES:** Preserve unsigned execution-readiness constraints; no signing or broadcasting.

## Phase 01 — Repository and research readiness audit

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–20 specifications and available implementation evidence.
4. Verify current strategy research workflows.
5. Inspect feature engineering and historical dataset provenance.
6. Inspect BTBS backtesting and walk-forward validation.
7. Review strategy experiment registries and artifact storage.
8. Inspect existing job schedulers, workers, queues and checkpoints.
9. Inspect statistical validation and multiple-testing controls.
10. Inspect portfolio, risk and liquidity models.
11. Inspect governance, certification and strategy approval controls.
12. Inspect PostgreSQL schemas, APIs and dashboards.
13. Identify computational resource limits and reliability risks.
14. Identify missing components, bypass paths and integration blockers.
15. Produce a detailed readiness audit and proposed architecture.

Do not assume previous missions have been implemented successfully.

**Do not modify code during Phase 01. Stop and wait for explicit approval.**

## Phase 02 — Research campaign framework

After explicit approval:

1. Define versioned research campaign specifications.
2. Define research objectives and hypothesis families.
3. Define eligible historical data windows.
4. Define training, validation and final holdout boundaries.
5. Define experiment and parameter-search limits.
6. Define compute, time, memory and storage budgets.
7. Define permitted strategy templates.
8. Define resource ownership and authorization.
9. Define cancellation and expiration behavior.
10. Preserve immutable campaign configuration fingerprints.
11. Define campaign lifecycle states.
12. Reject campaigns with incomplete validation plans.

Research campaigns must be explicitly authorized before execution.

## Phase 03 — Hypothesis generation and registry

Implement:

1. Structured hypothesis definitions.
2. Research rationale and expected mechanism.
3. Strategy family and eligible subnet scope.
4. Feature dependencies.
5. Expected holding period and trading horizon.
6. Economic feasibility assumptions.
7. Null and alternative hypotheses where appropriate.
8. Hypothesis deduplication.
9. Experiment family tracking.
10. Rejection and negative-result preservation.
11. Versioned hypothesis lineage.
12. Approval boundaries for generated hypotheses.

Automated hypothesis generation may propose research ideas but must not grant trading authority.

## Phase 04 — Research workflow orchestration

Design deterministic dependency graphs covering:

1. Data readiness validation.
2. Point-in-time dataset construction.
3. Feature generation.
4. Strategy candidate configuration.
5. Training-only parameter optimization.
6. Historical backtesting.
7. Walk-forward validation.
8. Statistical evaluation.
9. Liquidity and capacity evaluation.
10. Portfolio and risk evaluation.
11. Artifact persistence.
12. Candidate review.

Requirements:

- Explicit dependencies.
- Idempotent execution.
- Deterministic job identifiers.
- Versioned input and output artifacts.
- Safe retry behavior.
- Restart recovery.
- Failure propagation.
- No unauthorized side effects.

## Phase 05 — Resource budgeting and scheduling

Implement:

1. Campaign-level compute budgets.
2. Maximum experiment counts.
3. Worker concurrency limits.
4. Memory and storage quotas.
5. Runtime and timeout limits.
6. Job priority policies.
7. Retry budgets.
8. Resource reservation and release.
9. Cancellation propagation.
10. Fairness across authorized campaigns.
11. Budget exhaustion handling.
12. Resource utilization audit records.

Duplicate or retried jobs must not bypass budgets. Illustrative configuration values are not operational defaults; derive real limits from measured system capacity and approval.

## Phase 06 — Automated strategy experiments

Integrate existing validated research components:

1. Strategy template selection.
2. Feature configuration.
3. Historical dataset selection.
4. Parameter configuration.
5. Training-only optimization.
6. BTBS backtesting.
7. TAO ↔ Alpha swap cost modeling.
8. Liquidity and capacity constraints.
9. Walk-forward evaluation.
10. Risk and drawdown analysis.
11. Portfolio interaction analysis.
12. Reproducible result persistence.

Do not create a parallel backtesting engine unless the repository audit demonstrates a justified need.

## Phase 07 — Statistical evidence and overfitting controls

Implement:

1. Point-in-time feature validation.
2. Lookahead leakage checks.
3. Survivorship bias checks.
4. Chronological training and test separation.
5. Appropriate purging and embargo.
6. Multiple-testing correction where justified.
7. Research family and trial count tracking.
8. Parameter-search overfitting diagnostics.
9. Statistical uncertainty evaluation.
10. Baseline comparisons.
11. Untouched final holdout protection.
12. Evidence-based candidate rejection.

Do not repeatedly evaluate the final holdout during candidate search.

Do not report statistical significance without documenting assumptions and test selection.

## Phase 08 — Experiment intelligence

Research bounded methods for:

1. Prioritizing experiments.
2. Avoiding redundant trials.
3. Detecting low-value parameter searches.
4. Allocating research budgets.
5. Comparing expected information gain.
6. Early stopping where statistically justified.
7. Preserving exploration diversity.
8. Tracking uncertainty.
9. Preventing priority starvation.
10. Recording scheduling decisions.
11. Explaining prioritization.
12. Comparing intelligent scheduling against simple baselines.

Experiment intelligence must not override statistical validation or resource limits.

## Phase 09 — Strategy candidate evaluation

Evaluate:

1. Out-of-sample performance.
2. Risk-adjusted returns.
3. Drawdown and tail risk.
4. Transaction costs.
5. Liquidity capacity.
6. Turnover.
7. Strategy stability.
8. Market regime robustness.
9. Portfolio diversification contribution.
10. Statistical uncertainty.
11. Reproducibility.
12. Governance eligibility.

Reject candidates with insufficient evidence rather than inventing confidence.

## Phase 10 — Champion–challenger research

Implement:

1. Approved champion references.
2. Challenger candidate versions.
3. Comparable historical periods.
4. Comparable virtual capital.
5. Comparable transaction cost assumptions.
6. Comparable risk constraints.
7. Paired performance comparisons where appropriate.
8. Statistical uncertainty evaluation.
9. Multiple-testing awareness.
10. Reproducible comparison artifacts.
11. Explicit research recommendations.
12. No automatic promotion.

A challenger may be recommended for human review but must not replace the champion automatically.

## Phase 11 — Research artifact reproducibility

Persist:

1. Source code revision.
2. Dataset fingerprint.
3. Feature configuration.
4. Strategy version.
5. Parameter configuration.
6. Random seeds.
7. Runtime and dependency versions.
8. Backtest assumptions.
9. Validation plan.
10. Statistical evaluation results.
11. Artifact checksums.
12. Experiment lineage.
13. Failure and rejection records.
14. Reproduction status.

Use immutable or content-addressed artifacts where appropriate.

Do not claim reproducibility without replay verification.

## Phase 12 — Governance and candidate promotion

Integrate with Missions 15–17:

1. Separate research authorization from strategy activation.
2. Preserve immutable candidate versions.
3. Require validated research evidence.
4. Require independent governance review.
5. Require certification compatibility.
6. Require BTRS risk compatibility.
7. Require explicit authorized approval.
8. Prevent unauthorized activation.
9. Prevent approval inheritance.
10. Support revocation and expiration.
11. Preserve decision audit trails.
12. Restrict approved candidates to controlled BTPS experiments.

No automatic activation of new strategies.

## Phase 13 — Reliability and recovery

Test:

1. Worker termination.
2. Interrupted database transactions.
3. Duplicate job delivery.
4. Out-of-order completion.
5. Scheduler restart.
6. Artifact write interruption.
7. Campaign cancellation.
8. Resource budget exhaustion.
9. Stale dataset references.
10. Invalid runtime compatibility.
11. Concurrent experiment claims.
12. Recovery and reconciliation.

Require idempotency, bounded retries and fail-closed behavior.

Do not run destructive tests against production resources without approval.

## Phase 14 — PostgreSQL, API and dashboard

Implement or extend:

- Research campaign registry.
- Campaign configuration versions.
- Hypothesis registry.
- Experiment dependency records.
- Job execution states.
- Resource budget records.
- Dataset provenance.
- Strategy candidate versions.
- Parameter search records.
- Backtest and validation references.
- Statistical evaluation results.
- Champion–challenger comparisons.
- Artifact checksums.
- Reproduction evidence.
- Candidate review decisions.
- Governance approval references.
- Incident and recovery records.

Dashboard requirements:

- Research campaign overview.
- Active and queued experiments.
- Resource consumption.
- Campaign budget utilization.
- Experiment dependency status.
- Research hypothesis history.
- Candidate evaluation results.
- Statistical validation warnings.
- Champion–challenger comparisons.
- Artifact provenance.
- Reproduction status.
- Pending governance reviews.
- Failures and recovery events.

Display only verified experiment results.

## Phase 15 — End-to-end integration and acceptance

Test:

1. Campaign authorization.
2. Research budget enforcement.
3. Hypothesis deduplication.
4. Experiment dependency scheduling.
5. Point-in-time dataset construction.
6. Leakage prevention.
7. BTBS integration.
8. Statistical evaluation correctness.
9. Multiple-testing tracking.
10. Final holdout protection.
11. Candidate ranking.
12. Champion–challenger isolation.
13. Artifact reproducibility.
14. Unauthorized promotion rejection.
15. Governance and certification compatibility.
16. Worker restart and idempotency.
17. Cancellation and quota enforcement.
18. PostgreSQL consistency.
19. API and dashboard correctness.
20. Execution safety.

Use deterministic fixtures and independent reference calculations.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated research and backtesting components.
- Do not fabricate blockchain data, strategy results or experiment evidence.
- Do not bypass runtime compatibility checks.
- Do not use future information.
- Do not optimize on the final holdout.
- Do not hide failed experiments or negative results.
- Do not bypass campaign budgets.
- Do not weaken BTRS controls.
- Do not bypass governance or certification.
- Do not automatically promote or activate strategies.
- Do not automatically increase approved risk exposure.
- Do not modify production databases without approval.
- Do not activate production services without approval.
- Keep `execution_enabled=false`.
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation phases.

## Mission acceptance criteria

- [ ] Research campaigns are versioned and explicitly authorized.
- [ ] Hypotheses and failed experiments are preserved.
- [ ] Experiment execution is deterministic and restart-safe.
- [ ] Research budgets cannot be bypassed by retries or duplicates.
- [ ] Point-in-time integrity and final holdout protection are enforced.
- [ ] Multiple-testing and selection bias are addressed.
- [ ] Candidates are evaluated for costs, liquidity, risk and robustness.
- [ ] Champion–challenger comparisons remain isolated.
- [ ] Research artifacts have verifiable provenance.
- [ ] Strategy activation requires separate human approval.
- [ ] BTRS and certification controls remain authoritative.
- [ ] `execution_enabled` remains `false`.

## Initial Cursor instruction — START HERE

**Begin with Phase 01 only.**

Inspect the actual repository and determine readiness for automated research campaigns, hypothesis registration, experiment orchestration, resource budgeting, statistical validation, candidate evaluation, reproducibility and governance.

Provide:

1. Existing functionality inventory.
2. Verified implementation status of previous missions.
3. Missing components and root causes.
4. Proposed research orchestration architecture.
5. Affected source files and PostgreSQL migrations.
6. Statistical validation and leakage prevention methods.
7. Resource scheduling and budget enforcement design.
8. Reproducibility and artifact provenance design.
9. Governance and candidate promotion controls.
10. Measurable acceptance criteria.
11. Testing plan and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Next mission preview

**Mission 22 — Research-to-Paper Deployment Automation, Release Governance & Continuous Strategy Validation.**

Focus: convert independently validated research candidates into reproducible, human-approved paper-trading releases, with controlled deployment, monitoring, rollback and continuous revalidation. No live trading.
