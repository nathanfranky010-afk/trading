# MISSION 36 — Full-System Integration, Cross-Module Consistency & End-to-End Operational Validation

**Bittensor TAO ↔ Alpha Quantitative Trading Platform**  
**Roadmap:** Mission 36 of 40 (proposed)  
**Safety:** `execution_enabled=false`; no private keys, signing, broadcasting, live orders, or live-money trading.

## Mission purpose

Verify that blockchain ingestion, analytics, signals, backtesting, risk management, paper trading, unsigned execution readiness, research agents, portfolio construction, monitoring, and strategy governance behave as **one coherent, reproducible, risk-governed system**. Individually correct modules can still fail at integration boundaries through contradictory state, stale evidence, duplicated processing, inconsistent virtual accounting, or incomplete recovery.

This is a development specification, **not evidence that previous missions are implemented**. Cursor must audit actual code and implementation status before proposing changes.

## Objectives

- Verify full-system architecture, dependencies, versioned interfaces, and cross-module contracts.
- Trace certified blockchain data through analytics, signals, backtests, risk, and paper trading.
- Enforce point-in-time correctness, canonical chain finality, and downstream invalidation.
- Validate strategy, BTRS risk, execution intent, BTPS virtual ledger, and portfolio state consistency.
- Achieve retry-safe, idempotent business effects and transactional integrity under concurrency.
- Reproduce complete historical workflows deterministically with immutable evidence.
- Recover consistently from crashes, outages, interrupted jobs, reorgs, and corrections.
- Enforce agent permissions, independent certification, human approvals, and security boundaries.
- Validate observability, incidents, release/rollback safety, and independent operational certification.

## Target integration architecture

```text
BTIS — Canonical Blockchain Ingestion & Certified Historical Data
  ↓  finality, provenance, point-in-time availability
BTAS — Analytics & Feature Generation
  ↓  versioned, temporally valid features
BTSS — Strategy Signals
  ├──→ BTBS — Backtesting & Execution Simulation
  ├──→ BTRS — Authoritative Risk Decisions
  └──→ BTPS — Paper Trading & Immutable Virtual Ledger
              ↑ only policy-authorized paper actions
Portfolio Construction / Research Agents / Strategy Lifecycle
  ↓
Mission 36 — Cross-Module Contracts, Reconciliation, Replay,
             Failure Recovery, Security, Governance & Certification
  ↓
Independently Certified, Human-Governed, Paper-Only Operations
```

BTES remains **unsigned execution readiness only**. No integration path may enable live transaction execution.

## Fifteen development phases

| Phase | Title | Objective |
|---|---|---|
| 01 | Full Repository & Integration Readiness Audit | Inspect actual modules, dependencies, contracts, implementation gaps; **audit only** |
| 02 | Cross-Module Architecture & Interface Contracts | Versioned schemas, temporal semantics, commands, events, compatibility |
| 03 | Blockchain-to-Research Data Lineage | Finality, provenance, point-in-time availability, correction lineage |
| 04 | Strategy, Risk & Execution State Consistency | Signal intent, BTRS decisions, paper-only action authorization |
| 05 | Portfolio & Financial Ledger Reconciliation | TAO/Alpha virtual balances, fees, exposures, allocations, immutable events |
| 06 | Deterministic End-to-End Replay | Certified inputs, configuration fingerprints, replay equivalence |
| 07 | Idempotency, Concurrency & Transaction Integrity | Retry-safe effects, ordering, transactional boundaries, outbox where appropriate |
| 08 | Failure Recovery & State Reconstruction | Restart, checkpoint, reorg, interrupted processing, ledger recovery |
| 09 | Research Agent & Governance Integration | Least privilege, separation of duties, independent review, human approval |
| 10 | Data Correction & Certification Invalidation | Revocation and correction propagation through all dependent artifacts |
| 11 | Observability, Incidents & Operational Health | Traces, metrics, alerting, missing telemetry, incident evidence |
| 12 | Security, Release & Environment Controls | Authentication, authorization, migration, artifact, rollback, release gates |
| 13 | PostgreSQL, API & Integration Dashboard | Evidence registry, reconciliation, replay, health and certification views |
| 14 | Adversarial End-to-End Stress Testing | Reorgs, gaps, duplicates, crashes, concurrency, governance attacks |
| 15 | Independent Full-System Operational Certification | Reproducible end-to-end evidence and independent acceptance |

## Cross-module consistency requirements

| Boundary | Validation |
|---|---|
| BTIS → BTAS | Certified chain state, finality, temporal availability, provenance |
| BTAS → BTSS | Feature versions, signal timing, absence of future-data leakage |
| BTSS → BTBS | Reproducible intent and historical evaluation |
| BTSS → BTRS | Consistent risk assessment and exposure state |
| BTRS → BTPS | Policy-authorized paper actions only |
| BTBS ↔ BTPS | Comparable simulation semantics and reconciled accounting |
| BTPS ↔ Portfolio | Virtual balances, positions, allocations, and exposure consistency |
| BTES ↔ Governance | Unsigned readiness; no signing or broadcasting |
| Research Agents ↔ Governance | Least privilege, independent validation, human approval |
| Data Certification → Consumers | Correction, revocation, and invalidation propagation |
| PostgreSQL ↔ APIs | Transactional state, versioned contracts, audit integrity |
| Monitoring ↔ Operations | Telemetry freshness, incidents, recovery evidence |

## Mandatory system invariants

1. Historical decisions cannot use market information unavailable at decision time.
2. Paper actions cannot bypass required BTRS approval.
3. Retries cannot create duplicate paper-trading business effects.
4. Virtual portfolio balances reconcile with immutable ledger events.
5. Revoked data or models invalidate dependent certifications.
6. Agents cannot independently approve their own work.
7. Restart recovery cannot silently lose or duplicate authorized work.
8. Missing telemetry is **unknown/degraded**, never automatically healthy.
9. Releases cannot bypass security and independent certification gates.
10. No workflow enables live execution, signing, or broadcasting.

## Operational certification model

Proposed states: `NOT_EVALUATED → TESTING → VERIFIED → CERTIFIED`, with `BLOCKED`, `INSUFFICIENT_EVIDENCE`, `FAILED`, `EXPIRED`, `REVOKED`, and `RECERTIFICATION_REQUIRED`.

Bind certification to repository commit, build artifact, database migrations, environment/configuration fingerprint, data/model certificates, BTRS policy, test/replay fingerprints, reconciliation, recovery/security results, reviewer, scope, expiry, and invalidation triggers. Certification **does not authorize live trading**.

---

# COMPLETE CURSOR AGENT MASTER DEVELOPMENT PROMPT

## Role

Act as a principal Bittensor blockchain engineer, Python distributed systems architect, PostgreSQL engineer, quantitative trading systems architect, financial ledger reconciliation engineer, integration testing specialist, reliability/disaster recovery architect, security engineer, risk governance architect, research platform engineer, and independent operational certification reviewer.

## Primary objective

Design and integrate full-system integration, cross-module consistency, deterministic end-to-end validation, failure recovery, and independent operational certification into the existing Bittensor TAO ↔ Alpha quantitative trading platform. Verify that BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, portfolio research, agents, monitoring, and governance function as one coherent system. Detect contradictory state, broken lineage, duplicate processing, inconsistent accounting, stale certifications, unauthorized transitions, and unsafe recovery.

**Never assume earlier missions were implemented. Keep `execution_enabled=false`.**

### Phase 01 — Full repository and integration readiness audit

Before changing any code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES.
2. Review established architecture and development principles.
3. Inspect Missions 01–35 specifications **and actual implementation evidence**.
4. Verify module boundaries and dependency contracts.
5. Inspect schemas, migrations, transaction boundaries.
6. Inspect chain ingestion, finality, data certification.
7. Inspect analytics, features, signal provenance.
8. Inspect backtesting and execution simulation integration.
9. Inspect BTRS authority and policy versions.
10. Inspect BTPS virtual ledger, positions, execution events.
11. Inspect portfolio construction, allocation, rebalancing.
12. Inspect agents, independent validation, lifecycle governance.
13. Inspect monitoring, drift detection, invalidation.
14. Inspect retries, idempotency, concurrency, event ordering.
15. Inspect restart recovery, reconstruction, disaster recovery.
16. Inspect APIs, authentication, authorization, audit records.
17. Inspect observability, incidents, security, release certification.
18. Identify integration gaps, root causes, affected components.
19. Produce a readiness audit and proposed integration architecture.

**STOP after Phase 01. No code, migration, configuration, or production changes until the user explicitly approves.**

### Phase 02 — Cross-module architecture and interface contracts

After explicit approval, define canonical interfaces; event/command schemas; contract versioning; temporal availability; provenance; state transitions; errors/retries; idempotency identifiers; correlation/trace identifiers; authorization boundaries; BTRS bindings; certification dependencies; compatibility/migration rules; conformance tests; immutable integration evidence. Reuse repository conventions.

### Phase 03 — Blockchain-to-research data lineage

Implement canonical chain dependencies; finality/reorg handling; historical state reconstruction; certification checks; feature and signal provenance; strategy version binding; event/availability times; correction lineage; missing data classification; dependency tracking; point-in-time replay; dataset fingerprints; independent lineage validation; immutable evidence. Never allow future-known data into historical decisions.

### Phase 04 — Strategy, risk and execution state consistency

Implement strategy intent and signal contracts; risk assessment requests; BTRS decision IDs; policy version binding; approval expiry; paper action authorization; execution simulation consistency; unsigned BTES boundaries; rejection handling; state transitions; duplicate prevention; risk reconciliation; independent checks; immutable evidence. BTRS remains authoritative.

### Phase 05 — Portfolio and financial ledger reconciliation

Implement virtual TAO and Alpha reconciliation; fees; simulated swap accounting; allocation and capital budgets; exposures; valuation assumptions; event ordering; duplicate/missing event detection; immutable corrections; deterministic ledger replay; independent reference reconciliation; financial certification evidence. Never rewrite historical ledger events silently.

### Phase 06 — Deterministic end-to-end replay

Implement certified historical input selection; repository/config/model/risk policy fingerprints; random seed control; chain, analytics, signal, backtest, risk, paper, and portfolio replay; output fingerprint comparisons; divergence diagnosis; independent reproducibility evidence. State explicit determinism assumptions.

### Phase 07 — Idempotency, concurrency and transaction integrity

Implement stable idempotency keys; duplicate command detection; retry-safe processing; transactional state changes; concurrent risk/paper controls; ledger integrity; ordering; worker restart behavior; outbox or equivalent where appropriate; partial transaction recovery; deadlock/timeout handling; concurrency stress tests; invariant checks; audit evidence. Guarantee idempotent **business effects**, not impossible universal exactly-once network delivery.

### Phase 08 — Failure recovery and state reconstruction

Implement worker/API restart recovery; database loss handling; interrupted jobs; checkpoint integrity; replay-based reconstruction; reorg/correction recovery; paper ledger and portfolio reconstruction; certification recovery; measured recovery time/point; independent validation; immutable recovery evidence. Never run destructive production recovery tests without authorization.

### Phase 09 — Research agent and governance integration

Implement agent identities/permissions; task authorization; experiment scope; version governance; reviewer separation; certification authority; human approvals; paper promotion controls; portfolio allocation governance; BTRS enforcement; suspension/retirement; unauthorized transition rejection; independent checks; audit trails. No agent self-certification or autonomous activation.

### Phase 10 — Data correction and certification invalidation

Implement dataset/reorg correction detection; feature/signal/backtest/execution model/strategy/portfolio/monitoring baseline/research lifecycle invalidation; downstream notifications; fail-closed stale evidence; recertification; independent invalidation checks; immutable audit history. Never continue silently with revoked evidence.

### Phase 11 — Observability, incidents and operational health

Implement cross-module trace IDs; structured logs; trace propagation; data freshness; worker health; backlog; risk decisions; paper reconciliation alerts; certificate freshness; contract failures; recovery monitoring; incident severity; root-cause evidence; independent operational review; audit records. Missing telemetry is not healthy.

### Phase 12 — Security, release and environment controls

Implement environment isolation; authentication/authorization; least privilege; secrets boundaries; execution-disabled enforcement; migration validation; build fingerprints; dependency integrity; release gates; rollback validation; security regression; independent review; environment certification; immutable release evidence. Never introduce private keys or live execution.

### Phase 13 — PostgreSQL, API and integration dashboard

Implement/extend integration contract registry; compatibility results; traces; lineage; risk decision and paper ledger reconciliation; portfolio consistency; replay jobs/fingerprints; idempotency/retry/concurrency evidence; recovery validation; agent audit; certification dependency graph; invalidation; health; incidents; security/release evidence; independent certifications; audit trails.

Dashboard: integration overview; dependency graph; contracts; lineage; risk/paper consistency; virtual ledger; portfolio; deterministic replay; idempotency; concurrency; recovery; agent governance; certification dependencies; invalidation; operational health; incidents; security/release; independent certification; audit history. Distinguish tested paper-only readiness from live-trading authorization.

### Phase 14 — Adversarial end-to-end stress testing

Test isolated scenarios: chain reorg during analytics; delayed finality; missing observations; stale data; duplicate signals; concurrent risk decisions; duplicate paper actions; interrupted ledger writes; insufficient virtual capital; portfolio conflicts; worker crash; database outage; out-of-order events; stale strategy certificates; revoked execution models; unauthorized agent approval; unauthorized risk escalation; monitoring outage; failed migration; interrupted release/rollback. Use deterministic fixtures and isolated environments. No live blockchain transactions.

### Phase 15 — Independent full-system operational certification

Verify module contracts; certified lineage; point-in-time correctness; analytics/signals; backtesting/execution simulation; BTRS authority; BTPS ledger; portfolio consistency; deterministic replay; idempotency/concurrency; recovery; agent permissions; independent governance; invalidation; monitoring/incidents; PostgreSQL/APIs; dashboard; security; release/rollback; regression tests; execution safety. Require reproducible evidence and independent review.

## Strict development requirements

- Preserve architecture and principles; reuse verified components.
- Never assume past mission implementation or fabricate test/certification evidence.
- Prevent future-data leakage and silent financial history edits.
- Enforce idempotent business effects, BTRS authority, and separation of duties.
- No agent self-certification, automatic strategy/portfolio activation, or risk escalation.
- Never ignore revoked evidence or perform unauthorized production changes.
- Never run destructive production tests; missing telemetry is not healthy.
- **Keep `execution_enabled=false`.** No private keys, signing, broadcasting, or live trades.
- **Phase 01 audit only; explicit user approval required for implementation.**

## Initial Cursor instruction — execute now

Begin with **Phase 01 only**. Inspect the actual repository for full-system integration, contracts, chain-to-strategy lineage, BTRS/BTPS reconciliation, portfolio consistency, deterministic replay, idempotency/concurrency, recovery, agent governance, invalidation, observability, security, release controls, and independent certification.

Produce:

1. Existing functionality inventory.
2. Verified status of previous missions.
3. Integration gaps and root causes.
4. Proposed full-system architecture.
5. Affected source files and migrations.
6. Contract and lineage methodology.
7. Risk/ledger/portfolio reconciliation design.
8. Replay and idempotency plan.
9. Recovery and reconstruction approach.
10. Agent permissions and governance safeguards.
11. Invalidation and observability plan.
12. Security/release validation methodology.
13. Independent testing/certification plan.
14. Measurable acceptance criteria.
15. Recommended implementation sequence.

**Do not modify code until I explicitly approve the plan.**

---

## Mission 36 acceptance checklist

- [ ] Actual repository and prior mission dependencies audited independently.
- [ ] Cross-module contracts versioned and validated.
- [ ] Chain-to-strategy lineage enforces point-in-time correctness.
- [ ] BTRS decisions enforced throughout paper workflows.
- [ ] BTPS balances and portfolio exposures reconcile with immutable ledger evidence.
- [ ] End-to-end replay deterministic under documented conditions.
- [ ] Retries and concurrency cannot duplicate business effects.
- [ ] Recovery preserves authorized state without silent loss or duplication.
- [ ] Agents cannot bypass certification or human governance.
- [ ] Corrections/revocations invalidate dependent evidence.
- [ ] Monitoring detects integration failures and missing telemetry.
- [ ] Independent certification confirms `execution_enabled=false` and no live transactions.

## Next mission preview

**Mission 37 — Production-Grade Operational Acceptance, Reliability Engineering & Continuous Service-Level Certification.** Verify sustained paper-only platform reliability, workload endurance, capacity, incident response, recovery objectives, monitoring completeness, and ongoing operational certification. Proposed roadmap continues toward **Mission 40 — Final System Acceptance & Project Closure**.
