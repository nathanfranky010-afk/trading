# MISSION 35 — Autonomous Research Validation, Strategy Lifecycle Control & Continuous Evidence-Based Improvement

**Project:** Bittensor TAO ↔ Alpha Quantitative Trading Platform  
**Roadmap:** Mission 35 of proposed 40  
**Safety:** `execution_enabled=false`; no private keys, signing, broadcasting, live orders, or live-money trading.

## Mission overview

Mission 35 establishes an evidence-driven research lifecycle that can discover, investigate, validate and propose improvements to TAO ↔ Alpha trading strategies without granting research agents autonomous trading, strategy activation, risk escalation or self-certification authority.

Mission 34 proposed adaptive strategy monitoring and portfolio drift detection. Mission 35 turns monitoring evidence into governed research hypotheses, reproducible experiments, independently validated revisions, human-approved paper-trading promotion, observation, suspension, retirement and recertification.

**Central question:** How can the platform continuously improve strategies while preventing overfitting, uncontrolled revisions, unauthorized deployment and risk escalation?

**Dependency caveat:** Earlier mission specifications are not proof of implementation. Cursor must audit the actual repository before making changes.

## Mission objectives

- Evidence-based hypothesis generation and research prioritization.
- Versioned strategy definitions, parameters, features and model dependencies.
- Isolated, resource-bounded, deterministic experiments and immutable lineage.
- Out-of-sample, walk-forward, statistical uncertainty and multiple-testing controls.
- Protocol-aware execution simulation and liquidity/cost robustness.
- Portfolio and BTRS risk evaluation before any promotion proposal.
- Independent research and model certification with separation of duties.
- Human-approved, paper-only strategy promotion and activation.
- BTPS paper observations and evidence-linked feedback loops.
- Conservative suspension, retirement, recertification and rollback references.
- PostgreSQL, API, dashboard, monitoring, audit and security integration.

## Target architecture

```text
Certified evidence (M31 data, M32 execution, M33 portfolios, M34 monitoring)
                              |
                Research hypotheses and proposals
                              |
             Isolated reproducible experiments
                              |
        Statistical + execution + portfolio validation
                              |
                  Independent model review
                              |
                 Human governance approval
                              |
                 BTPS PAPER ONLY (BTRS gate)
                              |
              Monitor → recertify / suspend / retire
```

Research agents may propose and investigate, but must not certify themselves, activate strategies, change approved allocations, bypass BTRS, or trade live.

## Fifteen development phases

| Phase | Module | Objective |
|---|---|---|
| 01 | Repository & Research Lifecycle Readiness Audit | Verify actual implementation, agent permissions, governance and dependencies; **audit only** |
| 02 | Strategy Lifecycle Contracts & State Machine | Define immutable versions, states, transitions, evidence and approval boundaries |
| 03 | Autonomous Research Hypothesis Generation | Generate traceable, falsifiable hypotheses from certified evidence |
| 04 | Research Experiment Orchestration | Run isolated, reproducible and resource-bounded experiments |
| 05 | Strategy Revision & Version Control | Maintain immutable candidates, configuration and lineage |
| 06 | Statistical Validation & Overfitting Controls | Enforce out-of-sample, walk-forward and multiple-testing safeguards |
| 07 | Execution-Aware Strategy Revalidation | Include realistic TAO/Alpha swap costs, liquidity and execution uncertainty |
| 08 | Portfolio Impact & Risk Evaluation | Evaluate capital, correlation, capacity and BTRS constraints |
| 09 | Independent Research & Model Validation | Verify evidence and enforce reviewer separation |
| 10 | Research-to-Paper Promotion Governance | Require human approval and fail-closed paper-only activation |
| 11 | Continuous Paper Observation & Feedback | Link BTPS outcomes and monitoring drift to new research |
| 12 | Strategy Suspension, Retirement & Recertification | Govern invalidation, conservative restrictions and reinstatement |
| 13 | PostgreSQL, API & Research Dashboard | Persist experiment evidence, approvals and lifecycle audit |
| 14 | Adversarial Research & Agent Safety Testing | Test leakage, forged evidence, permissions and unauthorized transitions |
| 15 | End-to-End Strategy Lifecycle Certification | Independently certify the full research-to-paper lifecycle |

## Lifecycle model

Primary progression:

`IDEA → HYPOTHESIS → EXPERIMENTING → VALIDATING → INDEPENDENT_REVIEW → PAPER_APPROVED → PAPER_ACTIVE → MONITORING`

Other states: `REJECTED`, `INSUFFICIENT_EVIDENCE`, `REVALIDATION_REQUIRED`, `SUSPENDED`, `RETIRED`, `EXPIRED`, `REVOKED`.

All transitions require versioned preconditions, authorization, immutable evidence, audit events and fail-closed handling. Paper approval does not authorize live execution.

## Research validation matrix

| Domain | Required evidence |
|---|---|
| Hypothesis | Explicit mechanism, assumptions, falsification criteria |
| Data | Certification, availability timestamps, lineage |
| Reproducibility | Code, parameters, environment, versions and seeds |
| Statistics | Sample sufficiency, uncertainty, multiple-testing controls |
| Generalization | Out-of-sample, walk-forward and regime evaluation |
| Execution | TAO/Alpha swap mechanics, fees, impact, liquidity, latency |
| Portfolio | Correlation, concentration, capital competition, capacity |
| Risk | BTRS policy, drawdown, tail risk, conservative limits |
| Review | Independent reviewer, reproducible reference checks |
| Governance | Human approvals, expiry, revocation and audit trail |

## Research agent permissions

**Allowed within authorization:** Generate hypotheses, run approved isolated experiments, analyze degradation, propose revisions, recommend conservative restrictions, and assemble evidence.

**Not allowed:** Self-certification, unilateral strategy or portfolio activation, allocation or risk-limit increases, governance bypass, private key access, transaction signing or broadcasting.

---

# COMPLETE CURSOR AGENT MASTER DEVELOPMENT PROMPT

## Role

Act as a principal Bittensor blockchain engineer, Python quantitative trading systems architect, PostgreSQL database engineer, quantitative research scientist, statistical validation specialist, multi-agent research orchestration architect, strategy governance engineer, execution modeling specialist, portfolio risk architect, paper-trading systems engineer, independent model validation reviewer, and security-focused lifecycle governance specialist.

## Primary objective

Design and integrate a comprehensive autonomous research validation, strategy lifecycle control, continuous evidence-based improvement, and independent certification framework into the existing Bittensor TAO ↔ Alpha quantitative trading platform.

Enable authorized research agents to generate hypotheses, investigate strategy degradation, propose revisions, conduct reproducible experiments, and produce independently verifiable evidence. Control the complete lifecycle from hypothesis through validation, independent review, human-approved paper promotion, monitoring, suspension, recertification and retirement.

Integrate with BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, data certification, execution simulation, portfolio construction, monitoring, research governance, observability, security and release certification **only where actually implemented**.

**Never assume previous missions are implemented. Never enable live execution.**

## PHASE 01 — Repository and research lifecycle readiness audit (AUDIT ONLY)

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review existing architecture and development principles.
3. Compare Missions 12–34 specifications with actual implementation evidence.
4. Verify current strategy research workflows.
5. Inspect research agent orchestration and permissions.
6. Inspect hypothesis generation and experiment tracking.
7. Inspect strategy versions, configurations and lineage.
8. Inspect BTBS backtesting and statistical validation.
9. Inspect execution-aware simulation and robustness certification.
10. Inspect portfolio construction and allocation governance.
11. Inspect BTPS paper promotion, fills, virtual balances and observation.
12. Inspect BTRS risk policies and authority.
13. Inspect monitoring, degradation and drift evidence.
14. Inspect independent review and separation of duties.
15. Inspect approval, suspension, recertification and retirement workflows.
16. Inspect PostgreSQL schemas, migrations, APIs, dashboards, alerts and tests.
17. Inspect incident response, security, release and operational certification.
18. Identify missing capabilities, root causes, integration and migration risks.
19. Deliver a detailed readiness audit, architecture proposal and acceptance plan.

**Do not change code, database schema, configuration, or production state in Phase 01. Stop and wait for explicit user approval before Phase 02 or any implementation.**

## PHASE 02 — Strategy lifecycle contracts and state machine

After explicit approval:

1. Define strategy identity and immutable versions.
2. Define hypothesis and experiment identities.
3. Define lifecycle states and transitions.
4. Define transition permissions and preconditions.
5. Define certification dependencies.
6. Define BTRS policy bindings.
7. Define human approval requirements.
8. Define expiry and revocation rules.
9. Define suspension and retirement semantics.
10. Define evidence provenance and immutable audit events.
11. Define fail-closed transitions and idempotency.
12. Reuse repository contracts; avoid parallel governance authorities.

## PHASE 03 — Autonomous research hypothesis generation

1. Retrieve certified observations, strategy drift and regime evidence.
2. Identify and classify research opportunities.
3. Generate testable, falsifiable hypotheses with explicit mechanisms.
4. Record assumptions, expected outcomes and falsification criteria.
5. Check data sufficiency, duplicate hypotheses and priority.
6. Enforce agent permissions and research resource budgets.
7. Preserve hypothesis lineage, rationale and immutable evidence.
8. Distinguish hypotheses from established facts.

## PHASE 04 — Research experiment orchestration

1. Implement experiment registry and authorized job scheduling.
2. Assign agents with least-privilege permissions.
3. Use isolated execution environments and resource quotas.
4. Bind datasets, strategy versions, parameters and random seeds.
5. Support checkpoints, retries, failure classification and replay.
6. Fingerprint outputs, artifacts and environments.
7. Store audit evidence and verify independent reproducibility.
8. Avoid unauthorized production experiments.

## PHASE 05 — Strategy revision and version control

1. Define immutable strategy versions and parent-child lineage.
2. Track parameter, signal logic, feature and model changes.
3. Track execution and risk assumption changes.
4. Record revision rationale and baseline comparisons.
5. Check compatibility and preserve rollback references.
6. Fingerprint each version and require independent revision review.
7. Never overwrite approved versions or historical results.

## PHASE 06 — Statistical validation and overfitting controls

1. Enforce chronological train/validation/test separation.
2. Implement walk-forward and out-of-sample evaluation.
3. Correct for multiple hypotheses, selection bias and data snooping.
4. Evaluate sample sufficiency, uncertainty and parameter sensitivity.
5. Test regime robustness, leakage and performance stability.
6. Compare against versioned baselines and independent reference checks.
7. Never certify solely on in-sample performance.

## PHASE 07 — Execution-aware strategy revalidation

1. Require certified execution-model dependencies.
2. Simulate applicable TAO/Alpha swap protocol rules.
3. Include liquidity feasibility, impact, fees and latency.
4. Model failure scenarios, trade-size sensitivity and capacity uncertainty.
5. Compare gross versus net performance under stress.
6. Reconcile BTBS and BTPS semantics and model versions.
7. Store independent validation evidence.
8. Never represent simulated fills as actual on-chain executions.

## PHASE 08 — Portfolio impact and risk evaluation

1. Check strategy portfolio eligibility and correlations.
2. Analyze shared subnet exposures, concentration and capital competition.
3. Evaluate liquidity, execution costs, drawdown and tail-risk contribution.
4. Check risk budget usage and allocation feasibility.
5. Apply BTRS policy as authoritative and fail closed on uncertainty.
6. Require independent portfolio impact evidence.

## PHASE 09 — Independent research and model validation

1. Maintain reviewer registry and separation of duties.
2. Check statistical, execution, portfolio and data evidence.
3. Bind decisions to exact strategy versions and reproducible artifacts.
4. Verify reference calculations and reviewer authorization.
5. Record certification, expiry, revocation and immutable review history.
6. Prevent research agents from certifying their own work.

## PHASE 10 — Research-to-paper promotion governance

1. Check eligibility, certification, strategy and model versions.
2. Check risk and portfolio compatibility.
3. Define explicit paper-trading scope and approval expiry.
4. Require human approval and support revocation.
5. Enforce authorized activation, fail-closed promotion and audit records.
6. Require independent governance validation.
7. Never automatically activate strategies or enable live trading.

## PHASE 11 — Continuous paper observation and feedback

1. Track approved paper strategies and BTPS virtual performance.
2. Compare expected and observed outcomes.
3. Attribute execution, liquidity, signal, regime and portfolio differences.
4. Monitor risk budgets and data quality.
5. Generate degradation incidents and evidence-linked new hypotheses.
6. Require independent monitoring validation and continuous audit records.
7. Feedback may initiate research, not automatic approval.

## PHASE 12 — Strategy suspension, retirement and recertification

1. Version conservative suspension policies and triggers.
2. Invalidate stale certifications and track expiry.
3. Support authorized paper suspension and retirement.
4. Preserve historical evidence and analyze downstream dependencies.
5. Define revalidation and reinstatement eligibility.
6. Require human approval and BTRS compatibility for reinstatement.
7. Preserve rollback references, independent recertification and audit history.
8. Automate only policy-authorized conservative restrictions.

## PHASE 13 — PostgreSQL, API and research dashboard

Implement or extend (after repository inspection):

- Hypothesis and strategy lifecycle registries.
- Immutable strategy versions and parent-child lineage.
- Experiment jobs, configuration versions and dataset fingerprints.
- Statistical, execution-aware and portfolio validation results.
- Risk policy bindings and independent reviewer records.
- Research certifications, expiry and invalidation.
- Paper promotion proposals, human approvals and revocations.
- BTPS observations, degradation incidents and feedback links.
- Suspension, retirement, recertification and rollback references.
- Agent permission logs and immutable audit history.

Dashboard: lifecycle overview, hypotheses, experiment queue/results, strategy versions, statistical and walk-forward validation, execution-aware performance, portfolio impact, BTRS risk, independent review, certifications, approval queue, paper observation, degradation, suspension/retirement, recertification, agent activity and audit history.

Clearly distinguish proposed, validated, certified, approved, paper-active, suspended and retired strategies.

## PHASE 14 — Adversarial research and agent safety testing

Use deterministic isolated fixtures to test:

1. Fabricated evidence and missing dataset certification.
2. Lookahead leakage, data snooping and multiple-testing inflation.
3. Overfit revisions and nonreproducible experiments.
4. Unauthorized agent actions and self-certification attempts.
5. Strategy version tampering and invalid execution models.
6. Infeasible liquidity and BTRS policy violations.
7. Unauthorized risk increases or paper activation.
8. Revoked approvals, missing telemetry and expired certification.
9. Paper performance degradation and interrupted transitions.
10. No signing, broadcasting or live transactions.

## PHASE 15 — End-to-end strategy lifecycle certification

Verify independently:

1. Certified data and traceable hypothesis generation.
2. Agent permissions and isolated reproducible experiments.
3. Immutable strategy versions and statistical/out-of-sample validation.
4. Execution-aware and portfolio-aware robustness.
5. BTRS authority and independent research certification.
6. Human-approved paper promotion and BTPS virtual accounting.
7. Continuous monitoring, conservative suspension and retirement.
8. Recertification, revocation and downstream invalidation.
9. PostgreSQL, APIs, dashboards, observability and security.
10. Regression tests, immutable evidence and execution safety.

## Strict development rules

- Preserve established architecture and development principles.
- Verify actual implementation of all dependencies before use.
- No fabricated research evidence, statistical confidence or performance.
- No lookahead leakage, hidden data snooping or in-sample-only certification.
- No silent changes to approved strategies or historical records.
- No research-agent self-certification or autonomous strategy activation.
- No BTRS bypass, unauthorized risk increases or governance overrides.
- No destructive production changes or tests without authorization.
- Missing telemetry must not be interpreted as healthy.
- `execution_enabled=false` throughout.
- Never request private keys, sign or broadcast blockchain transactions.
- **Phase 01 is audit only; explicit approval is mandatory before implementation.**

## Initial Cursor instruction — START HERE

Read this entire Mission 35 specification and begin **Phase 01 only**. Inspect the actual repository for research hypotheses, experiment orchestration, strategy versions, statistical validation, execution-aware testing, portfolio impact, independent certification, human-approved paper promotion, monitoring, suspension, retirement and recertification.

Return:

1. Existing functionality inventory with file references.
2. Verified prior-mission implementation status.
3. Missing lifecycle capabilities and root causes.
4. Proposed architecture and state machine.
5. Affected source files and migrations.
6. Agent permissions and separation-of-duties design.
7. Experiment and statistical validation methodology.
8. Execution/portfolio validation and BTRS/BTPS safeguards.
9. Human approval, suspension and recertification workflows.
10. Independent testing and certification plan.
11. Measurable acceptance criteria.
12. Recommended implementation sequence and risks.

**Do not modify code until I explicitly approve the plan.**

---

## Mission acceptance checklist

- [ ] Actual repository and dependencies audited.
- [ ] Hypotheses have evidence, assumptions and falsification criteria.
- [ ] Experiments are isolated, bounded, versioned and reproducible.
- [ ] Strategy revisions preserve immutable lineage.
- [ ] Statistical validation includes out-of-sample, walk-forward and multiple-testing safeguards.
- [ ] Execution-aware validation models applicable TAO/Alpha swap mechanics.
- [ ] Portfolio impacts and BTRS constraints independently evaluated.
- [ ] Research agents cannot self-certify.
- [ ] Paper promotion requires independent validation and human approval.
- [ ] BTPS feedback is evidence-linked and auditable.
- [ ] Suspension, retirement and recertification preserve governance history.
- [ ] `execution_enabled=false` and no live transactions.

## Next mission preview

**Mission 36 — Full-System Integration, Cross-Module Consistency & End-to-End Operational Validation.** Verify BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, research agents, data certification, execution simulation, portfolio allocation, monitoring and strategy lifecycle governance work together without contradictory state, duplicated authority, inconsistent accounting or broken evidence lineage.

**Roadmap note:** Mission 40 remains a proposed final acceptance and project-closure milestone, not a confirmed project endpoint.
