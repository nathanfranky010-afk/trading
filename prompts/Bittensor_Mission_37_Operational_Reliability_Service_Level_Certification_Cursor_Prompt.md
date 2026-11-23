# Mission 37 — Production-Grade Operational Acceptance, Reliability Engineering & Continuous Service-Level Certification

**Bittensor TAO ↔ Alpha Quantitative Trading Platform**  
**Proposed roadmap:** Mission 37 of 40

## Mission mandate

Establish an operational reliability, service-level engineering, continuous availability, incident response, recovery validation, and independent operational acceptance framework for the integrated research and paper-trading platform. Verify whether BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, research agents, governance, PostgreSQL, and APIs can operate consistently under sustained workloads and recover safely from faults.

**Non-negotiable:** `execution_enabled=false`. No private keys, signing, broadcasting, live orders, or live-money transactions. Previous mission specifications are not proof of implementation.

## Objectives

- Production-grade operational architecture and dependency ownership.
- Measured service-level indicators (SLIs), approved objectives (SLOs), and error budgets.
- Continuous chain ingestion, analytics, signals, risk, and paper-processing reliability.
- Worker supervision, scheduling, idempotency, and queue health.
- Capacity planning, performance regression checks, endurance and soak testing.
- PostgreSQL integrity, connections, backups, and recovery.
- Verified recovery time and recovery point objectives (RTO/RPO).
- Incident detection, escalation, diagnosis, runbooks, and postmortems.
- Release, migration, rollback, and configuration safety.
- Independent, continuously revocable operational certification.

## Target architecture

Certified Bittensor chain data and BTIS ingestion feed BTAS/BTSS/BTBS research, BTRS/BTPS/BTES risk-and-paper workflows, and governed research agents. Mission 37 adds a common reliability layer: service levels, telemetry, worker/queue health, capacity, endurance, recovery, incident response, release safety, and independent certification. Certified output is **paper-only operational readiness**, not authorization for live trading.

## 15-phase development plan

| Phase | Module | Objective |
|---|---|---|
| 01 | Repository & Operational Readiness Audit | Verify actual deployment, reliability, observability, and recovery capabilities; audit only |
| 02 | Service-Level Architecture & Reliability Contracts | Define services, owners, SLIs, SLOs, error budgets, and dependencies |
| 03 | Blockchain Ingestion & Data Freshness Reliability | Verify finality, block lag, source health, gaps, and reorg recovery |
| 04 | Research Pipeline & Worker Reliability | Ensure reliable analytics, signals, backtests, research jobs, and retries |
| 05 | Risk, Portfolio & Paper-Trading Continuity | Preserve BTRS authority, BTPS ledger integrity, and portfolio state |
| 06 | Performance, Capacity & Resource Engineering | Measure throughput, latency, backlogs, database capacity, and headroom |
| 07 | Sustained Endurance & Soak Testing | Detect long-duration degradation, resource leaks, and correctness failures |
| 08 | Recovery Objectives, Failover & Disaster Exercises | Verify restores, reconstruction, failover, and measured RTO/RPO |
| 09 | Observability, Alerting & Incident Response | Build actionable telemetry, severity, escalation, and diagnostics |
| 10 | Operational Runbooks & Human Recovery Controls | Establish authorized, reproducible recovery procedures |
| 11 | Release, Migration & Rollback Reliability | Validate changes, schema compatibility, deployment, and rollback |
| 12 | Continuous Operational Certification | Bind evidence to scope; expire, revoke, and recertify |
| 13 | PostgreSQL, API & Reliability Dashboard | Persist and expose health, reliability, incident, and certification evidence |
| 14 | Adversarial Reliability & Chaos Testing | Exercise controlled outages, overload, partial failures, and governance attacks |
| 15 | Independent Operational Acceptance Certification | Verify sustained reliability, recovery, governance, and paper-only safety |

## Candidate SLIs and measurement areas

| Domain | Candidate indicators |
|---|---|
| BTIS | Finalized block lag, completeness, reorg recovery, source availability |
| BTAS | Feature freshness, processing delay, data-quality failures |
| BTSS | Signal latency, missing decisions, stale inputs, version consistency |
| BTBS | Job completion, queue wait, reproducibility, resource use |
| BTRS | Decision latency, policy enforcement, correct rejection |
| BTPS | Event latency, virtual ledger reconciliation, duplicate business effects |
| Portfolio | Exposure freshness, allocation consistency, risk-budget correctness |
| Research agents | Authorized completion, failed jobs, permission violations |
| PostgreSQL | Transaction latency, connection saturation, backup/restore health |
| APIs | Availability, latency, error rate, authorization failures |
| Certification | Evidence freshness, revocation propagation, recertification |
| Recovery | Measured RTO/RPO and restored-state correctness |

Do not invent numeric thresholds; establish them from measured baselines and approved requirements.

## Operational invariants

1. Worker restart or retry cannot duplicate paper-trading business effects.
2. Recovered virtual balances and positions must reconcile to durable ledger evidence.
3. Delayed or nonfinal chain data cannot be treated as certified current state.
4. Missing or stale BTRS authorization must prevent dependent paper actions.
5. Missing telemetry is unknown/degraded, never healthy by default.
6. Failed recovery cannot silently resume dependent workflows.
7. Release cannot bypass migration, compatibility, security, or certification gates.
8. Expired/revoked certifications cannot be treated as valid.
9. Research agents cannot self-certify, authorize recovery, activate strategies, or increase risk.
10. No operational workflow may enable signing, broadcasting, or live execution.

## Incident severity model (proposed)

- **SEV-1:** Risk bypass, virtual ledger integrity failure, execution-safety violation. Contain immediately, fail closed, escalate to human authority.
- **SEV-2:** Major data outage, widespread pipeline failure, unreconciled state. Suspend affected workflows; diagnose, recover, reconcile.
- **SEV-3:** Partial degradation, repeated failures, SLO breach. Investigate, apply authorized conservative controls, track remediation.
- **SEV-4:** Low-impact anomaly or early-warning threshold. Record, monitor, and review per policy.

Severity definitions, thresholds, and response times require approval and validation.

---

# Cursor Agent Master Development Prompt

## Role

Act as a principal Bittensor blockchain engineer, Python distributed systems architect, PostgreSQL reliability engineer, quantitative trading infrastructure architect, site reliability engineer, performance engineer, disaster recovery architect, observability specialist, security engineer, risk governance architect, paper-trading systems engineer, and independent operational certification reviewer.

## Primary objective

Design and integrate comprehensive operational reliability, service-level engineering, sustained workload validation, recovery certification, incident response, and continuous operational acceptance into the existing Bittensor TAO ↔ Alpha platform.

Establish measurable reliability objectives; monitor critical services; validate sustained workloads; exercise controlled recovery; preserve risk and paper-trading consistency; and produce independently verifiable evidence. Integrate with BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, PostgreSQL, APIs, research agents, security, and release governance **where these actually exist**.

**Do not assume prior mission specifications were implemented. Do not enable live execution.**

## Phase 01 — Repository and operational readiness audit

**AUDIT ONLY — NO CODE CHANGES.**

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 01–36 specifications and actual implementation evidence.
4. Inspect runtime services, worker processes, and deployment topology.
5. Inspect service ownership, dependencies, and operational contracts.
6. Inspect blockchain ingestion reliability and data freshness.
7. Inspect analytics, signals, backtesting, and research job scheduling.
8. Inspect BTRS decision reliability and policy enforcement.
9. Inspect BTPS virtual ledger, portfolio state, and reconciliation.
10. Inspect PostgreSQL performance, backups, and transaction integrity.
11. Inspect API availability, authentication, and authorization.
12. Inspect monitoring, logging, metrics, tracing, and alerting.
13. Inspect SLI/SLO definitions and historical operational measurements.
14. Inspect capacity planning, endurance testing, and resource management.
15. Inspect incident response, runbooks, escalation, and postmortems.
16. Inspect recovery, failover, restore, and state reconstruction evidence.
17. Inspect release, migration, rollback, security, and certification controls.
18. Identify reliability gaps, root causes, operational risks, and affected components.
19. Produce a detailed readiness audit and proposed reliability architecture.

**STOP after Phase 01 and wait for explicit user approval before modifying code.**

## Phase 02 — Service-level architecture and reliability contracts

After approval: identify critical services; assign owners; map dependencies; define SLIs, proposed SLOs, measurement windows, error budgets, alert thresholds, degradation states, fail-closed behavior, escalation, evidence retention, certification scope, independent review, and contract tests. Derive thresholds from measurements and approved requirements.

## Phase 03 — Blockchain ingestion and data freshness reliability

Implement source health, finalized-block lag, chain-head/finality distinction, missing-block detection, reorg recovery, source disagreement, throughput, historical completeness, data-quality alerts, backfill reliability, certification freshness, authorized source failover, recovery evidence, independent validation, and immutable ingestion history. Never treat stale/nonfinal data as certified current state.

## Phase 04 — Research pipeline and worker reliability

Implement worker supervision, scheduling, queue monitoring, retries/backoff, idempotency, analytics and signal reliability, backtest orchestration, research-agent task reliability, quotas, interrupted-job recovery, poison-job isolation, latency metrics, independent reliability tests, and operational evidence. Retries must not duplicate business effects.

## Phase 05 — Risk, portfolio and paper-trading continuity

Implement BTRS availability and decision freshness, policy-version verification, paper-action authorization, BTPS ledger consistency, virtual TAO and Alpha reconciliation, portfolio exposure and capital budgets, risk budget monitoring, stale-state restrictions, recovery-safe actions, authorized conservative suspension, independent reconciliation, and immutable evidence. **BTRS remains authoritative.**

## Phase 06 — Performance, capacity and resource engineering

Characterize workloads; benchmark throughput and latency distributions; analyze queues, worker concurrency, CPU, memory, disk, PostgreSQL connections and queries, saturation, headroom, regressions, independent benchmark validation, and capacity evidence. Do not fabricate performance measurements.

## Phase 07 — Sustained endurance and soak testing

In isolated environments, run representative long-duration tests for ingestion, analytics, signals, backtests, research agents, and paper-ledger workloads. Detect memory/connection leaks, growing backlogs, resource exhaustion, and correctness drift. Require reproducible reports and independent review. Never run destructive load tests against production.

## Phase 08 — Recovery objectives, failover and disaster exercises

Define and validate RTO/RPO; verify backups and restores; exercise worker/API recovery, checkpoints, ingestion recovery, paper-ledger and portfolio reconstruction, certification state recovery, failover, measured objectives, independent verification, and immutable exercise records. A restarted process alone is not proof of correct recovery.

## Phase 09 — Observability, alerting and incident response

Implement structured logs, distributed tracing, metrics, health, freshness, queue, risk, ledger, database, and certification alerts; severity classification, deduplication, escalation, root-cause evidence, and independent incident-response tests. Missing telemetry is not healthy.

## Phase 10 — Operational runbooks and human recovery controls

Create versioned startup/shutdown, worker, database, ingestion, ledger, risk incident, and certification-invalidation runbooks; define escalation roles, human approvals, permissions, evidence checklists, post-incident verification, and simulation tests. Do not allow unauthorized autonomous recovery or risk escalation.

## Phase 11 — Release, migration and rollback reliability

Implement release fingerprints, compatibility checks, migration preflight, schema compatibility, configuration and dependency validation, approval gates, staged deployment, health checks, rollback compatibility, failed-deployment recovery, audit evidence, independent review, regression tests, and release certification. No unauthorized production deployment.

## Phase 12 — Continuous operational certification

Implement a certification registry binding SLIs, configuration, release, data/risk/recovery dependencies, incidents, and error budgets. Support expiration, revocation, recertification triggers, independent reviewer authority, fail-closed handling, and immutable audit history. Stale certifications are invalid.

## Phase 13 — PostgreSQL, API and reliability dashboard

Implement or extend: service registry/ownership; SLIs/SLOs/error budgets; health observations; worker/queue metrics; freshness measurements; risk availability; paper-ledger reconciliation; capacity and endurance results; backup verification; recovery exercises and RTO/RPO; incidents/alerts/escalations; runbook versions; release validation; certification dependencies; independent certifications; audit history.

Dashboard: operational health, dependencies, SLI/SLO and budgets, chain freshness, worker/queue reliability, risk availability, ledger and portfolio consistency, PostgreSQL, capacity, endurance, recovery, incidents, runbooks, releases, certifications, and audit evidence. Clearly distinguish paper-only operational acceptance from live-trading authorization.

## Phase 14 — Adversarial reliability and chaos testing

Use controlled isolated scenarios: RPC outage, delayed finalized blocks, reorg, worker crash, repeated job failure, queue backlog, DB connection exhaustion/restart, interrupted transaction, API outage, monitoring outage, stale risk decision, ledger reconciliation failure, portfolio inconsistency, resource exhaustion, backup restore failure, RTO violation, certification expiration, unauthorized agent recovery, and failed rollback. Do not execute live blockchain transactions.

## Phase 15 — Independent operational acceptance certification

Independently verify service contracts, SLIs/SLOs, ingestion, research pipelines, workers/queues, BTRS continuity, BTPS ledger, portfolio reconciliation, capacity, endurance, backups, recovery, RTO/RPO, observability, incident response, runbooks, release/rollback, certification, PostgreSQL/API, dashboard, security/governance, regression tests, and execution safety. Require reproducible evidence and reviewer separation.

## Strict development requirements

- Preserve established architecture and principles; reuse verified infrastructure.
- Do not assume earlier missions were implemented.
- Do not fabricate metrics, SLO compliance, certifications, or recovery results.
- Preserve point-in-time correctness and immutable paper-ledger history.
- Prevent duplicate business effects; preserve BTRS authority.
- Never allow agents to self-certify, activate strategies, or increase risk.
- Treat stale/revoked certifications and missing telemetry conservatively.
- Do not perform unauthorized production changes or destructive tests.
- **Keep `execution_enabled=false`.**
- **Never request private keys, sign, broadcast, or execute live blockchain transactions.**
- **Wait for explicit approval before implementation phases.**

## Initial Cursor instruction — Phase 01 only

Inspect the actual repository and assess service-level engineering, ingestion reliability, research/worker reliability, risk and paper continuity, capacity, endurance, recovery, incident response, runbooks, release safety, and continuous certification.

Deliver:

1. Existing operational functionality inventory.
2. Verified prior-mission implementation status.
3. Missing reliability capabilities and root causes.
4. Proposed reliability architecture.
5. Affected source files and PostgreSQL migrations.
6. SLI/SLO methodology.
7. Capacity and endurance testing plan.
8. BTRS/BTPS/portfolio continuity safeguards.
9. Recovery, failover, and RTO/RPO validation plan.
10. Incident response and runbooks.
11. Release and rollback approach.
12. Continuous certification and observability.
13. Independent testing and certification methodology.
14. Measurable acceptance criteria.
15. Recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

---

## Mission 37 acceptance checklist

- [ ] Actual repository implementation and prior mission dependencies audited.
- [ ] Critical services have measured SLIs, approved SLOs, and owners.
- [ ] Blockchain ingestion freshness and finality continuously verified.
- [ ] Research workers recover without duplicate business effects.
- [ ] BTRS authority remains enforceable through degradation and recovery.
- [ ] BTPS virtual balances and portfolio state reconcile after interruptions.
- [ ] Capacity and endurance tests use representative measured workloads.
- [ ] Backups, failover, and recovery exercises verify RTO/RPO.
- [ ] Observability detects degraded services and missing telemetry.
- [ ] Operational runbooks and incident escalation tested.
- [ ] Release and rollback preserve configuration and certification integrity.
- [ ] Independent operational acceptance verifies paper-only safety.

## Next mission preview

**Mission 38 — Independent Security, Governance & Adversarial System Acceptance Certification.** Validate authorization boundaries, agent permissions, risk governance, data integrity, strategy lifecycle, execution safety, and independent security acceptance.

**Start Mission 37 with Phase 01 audit only; no code changes before explicit approval.**
