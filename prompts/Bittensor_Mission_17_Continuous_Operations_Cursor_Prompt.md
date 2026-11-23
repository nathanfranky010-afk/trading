# MISSION 17 — Continuous Paper-Trading Operations, Certification Maintenance and Evidence-Based Strategy Improvement

## Role
Act as a principal quantitative trading systems architect, Bittensor blockchain specialist, Python software engineer, PostgreSQL engineer, quantitative research specialist, site reliability engineer, and trading governance architect.

## Primary objective
Design and integrate a continuous operations and evidence-based strategy improvement framework into the existing Bittensor TAO ↔ Alpha trading platform.

The system must maintain operational reliability, preserve paper-trading certification, evaluate strategy performance, conduct reproducible improvement experiments, and manage approved strategy changes without compromising risk controls.

**Real-money trading remains prohibited. `execution_enabled=false` must remain enforced.**

## Phase 01 — Repository and operational readiness audit
Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 11–16 artifacts and implementation evidence.
4. Verify certification framework and release decisions.
5. Inspect monitoring and alerting infrastructure.
6. Verify paper-trading workers and accounting.
7. Inspect strategy performance and drift monitoring.
8. Inspect research experiment persistence.
9. Verify strategy governance and approval controls.
10. Inspect deployment, rollback and recovery capabilities.
11. Review PostgreSQL schemas, APIs and dashboards.
12. Identify missing components, bypass paths and operational risks.
13. Produce a detailed gap analysis and proposed architecture.

Do not assume earlier missions have been implemented successfully.

## Phase 02 — Continuous operations framework
After explicit approval:

1. Define versioned operating policies.
2. Define operational review schedules.
3. Define component health requirements.
4. Define data freshness requirements.
5. Define worker and dependency readiness checks.
6. Define escalation and incident procedures.
7. Define evidence retention requirements.
8. Define operational ownership and authorization.
9. Define measurable service objectives.
10. Implement reproducible operational review records.

Monitoring must not silently change trading strategy configurations.

## Phase 03 — Certification maintenance
Implement:

1. Certification version tracking.
2. Certification scope tracking.
3. Certification expiration policies.
4. Evidence freshness checks.
5. Configuration fingerprint validation.
6. Dependency and runtime compatibility checks.
7. Certification invalidation after material changes.
8. Scheduled certification reviews.
9. Renewal decision audit records.
10. Fail-closed handling of invalid certification.

Certification renewal must require verified evidence. Do not automatically convert an expired certification into PASS.

## Phase 04 — Continuous strategy health evaluation
Monitor:

- Paper-trading net performance
- Realized and unrealized PnL
- Drawdown
- Volatility
- Strategy turnover
- Transaction costs
- Liquidity exposure
- Strategy drift
- Market regime changes
- Portfolio concentration
- Risk policy violations
- Data quality and freshness

Use statistically appropriate monitoring methods and minimum sample requirements. Do not interpret every short-term loss as proof of strategy deterioration.

## Phase 05 — Evidence-based research improvement pipeline
Implement:

1. Research hypothesis registration.
2. Strategy version isolation.
3. Dataset provenance and checksums.
4. Feature availability validation.
5. Parameter search records.
6. Training-only optimization.
7. Out-of-sample evaluation.
8. Robustness testing.
9. Transaction cost modeling.
10. Experiment reproducibility.
11. Research review decisions.
12. Evidence retention.

Do not use final holdout results for iterative optimization.

## Phase 06 — Champion–challenger experiments
Implement:

1. Champion strategy version references.
2. Challenger strategy version references.
3. Isolated experiment environments.
4. Consistent initial virtual capital.
5. Consistent market observation periods.
6. Consistent risk exposure assumptions.
7. Consistent transaction cost assumptions.
8. Statistical uncertainty evaluation.
9. Multiple-testing safeguards.
10. Comparative performance attribution.
11. Reproducible experiment results.
12. Explicit recommendation records.

Challengers must not modify the champion's active paper-trading state. Higher historical returns alone do not justify promotion.

## Phase 07 — Governance and controlled promotion
Integrate with Mission 15 governance:

1. Verify strategy version immutability.
2. Verify research evidence.
3. Verify certification compatibility.
4. Verify BTRS risk requirements.
5. Require authorized approval.
6. Record approval scope and expiration.
7. Prevent unauthorized replacement.
8. Prevent approval inheritance across versions.
9. Preserve transition audit records.
10. Require separate approval for reactivation.

No automatic promotion based solely on research performance.

## Phase 08 — Rollback and safe recovery
Implement:

1. Approved configuration snapshots.
2. Versioned strategy deployment records.
3. Safe rollback eligibility checks.
4. Virtual position reconciliation.
5. Pending simulated order handling.
6. Worker restart recovery.
7. Idempotent transition processing.
8. Certification compatibility checks.
9. Risk enforcement during rollback.
10. Rollback audit records.

Rollback must not restore revoked, expired or otherwise invalid approvals. If no safe approved rollback exists, suspend the affected strategy.

## Phase 09 — Operational reliability
Validate:

- Worker health
- Pipeline latency
- Checkpoint freshness
- Database consistency
- RPC availability
- Runtime compatibility
- Backlog recovery
- Duplicate processing prevention
- Incident alerting
- Resource utilization
- Paper-trading accounting reconciliation
- Safe shutdown and restart

Define measurable thresholds using observed operating requirements. Do not fabricate reliability measurements.

## Phase 10 — PostgreSQL and dashboard
Implement or extend:

- Operational review records
- Certification history
- Certification invalidation events
- Strategy health evaluations
- Research improvement proposals
- Champion–challenger experiments
- Comparative evaluation records
- Governance decisions
- Strategy deployment history
- Rollback events
- Incident and recovery records
- Evidence references

Dashboard requirements:

- Overall operational health
- Certification validity
- Strategy health
- Portfolio risk
- Paper-trading performance
- Active incidents
- Research experiments
- Champion–challenger comparisons
- Pending governance approvals
- Deployment and rollback history
- Data freshness
- Audit evidence

Display only verified results.

## Phase 11 — Scheduled reporting
Produce:

1. Daily operational health summaries.
2. Periodic paper-trading performance reports.
3. Strategy drift and risk reviews.
4. Certification status reports.
5. Incident and recovery summaries.
6. Research improvement reports.
7. Champion–challenger comparison reports.
8. Governance decision summaries.
9. Outstanding blocker reports.
10. Evidence-backed improvement recommendations.

Schedules and recipients must be configured explicitly. Do not claim reports were delivered unless delivery is verified.

## Phase 12 — Integration testing and acceptance
Test:

1. Certification expiration and invalidation.
2. Operational health evaluation.
3. Strategy performance monitoring.
4. Statistical calculation correctness.
5. Research dataset reproducibility.
6. Champion–challenger isolation.
7. Unauthorized strategy promotion rejection.
8. Approval expiration and revocation.
9. Safe rollback.
10. Unsafe rollback rejection.
11. Worker restart recovery.
12. Duplicate event prevention.
13. Database consistency.
14. Risk enforcement.
15. API authorization.
16. Dashboard correctness.
17. Scheduled report generation.
18. Existing regression tests.

Use deterministic fixtures and controlled synthetic scenarios for tests. Do not represent synthetic test results as actual trading performance.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated components.
- Do not fabricate blockchain data, signals, results or operational evidence.
- Do not bypass runtime compatibility checks.
- Do not use future information.
- Do not weaken BTRS controls.
- Do not bypass strategy governance.
- Do not automatically promote challengers.
- Do not automatically increase risk exposure.
- Do not automatically reactivate suspended strategies.
- Do not modify production databases without approval.
- Do not activate production services without approval.
- Keep `execution_enabled=false`.
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation phases.

## Measurable mission acceptance criteria

- [ ] Continuous operations are governed by versioned policies.
- [ ] Certification validity is checked and invalidated when necessary.
- [ ] Paper-trading performance is monitored using verified records.
- [ ] Research improvements are reproducible and point-in-time correct.
- [ ] Champion and challenger experiments remain isolated.
- [ ] Challenger promotion requires explicit governance approval.
- [ ] Rollback cannot restore invalid or revoked approvals.
- [ ] Operational incidents and recovery actions are auditable.
- [ ] Scheduled reports are generated from verified evidence.
- [ ] Worker recovery and database consistency pass tests.
- [ ] `execution_enabled` remains `false`.

## Initial Cursor instruction

**Begin with Phase 01 only.**

Inspect the actual repository and determine the current readiness of continuous operations, certification maintenance, strategy monitoring, research improvement, governance and rollback capabilities.

Provide:

1. Existing functionality inventory.
2. Verified implementation status of relevant previous missions.
3. Root causes of missing capabilities.
4. Proposed architecture.
5. Affected files and database migrations.
6. Statistical and mathematical methods.
7. Governance and rollback requirements.
8. Operational reliability objectives.
9. Measurable acceptance criteria.
10. Testing strategy and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Next mission

**Mission 18 — Multi-Strategy Portfolio Intelligence, Capital Efficiency & Risk-Adjusted Optimization.**
