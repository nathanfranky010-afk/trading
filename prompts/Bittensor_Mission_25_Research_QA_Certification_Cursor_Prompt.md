Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# MISSION 25 — Autonomous Research Quality Assurance, Agent Reliability Engineering and Continuous Governance Certification

## Role

Act as a principal quantitative research systems architect, Bittensor blockchain engineer, Python software architect, PostgreSQL engineer, multi-agent reliability engineer, statistical validation specialist, security testing engineer, site reliability engineer, and independent governance certification reviewer.

## Primary objective

Design and integrate a reproducible, independent quality assurance and continuous certification framework into the existing Bittensor TAO ↔ Alpha quantitative trading platform, including BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.

Evaluate research-agent correctness, evidence integrity, statistical validity, reproducibility, independence, operational reliability, security and governance compliance. Automated testing may generate evidence, detect failures and invalidate compromised eligibility. Agents must not independently approve their own certification, authorize strategy deployment, expand permissions, increase risk exposure or execute blockchain transactions.

**Non-negotiable:** `execution_enabled=false`; no private keys, transaction signing, broadcasting or live-money trading.

## Phase 01 — Repository and QA readiness audit (AUDIT ONLY)

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–24 specifications and available implementation evidence.
4. Verify multi-agent roles, contracts and orchestration.
5. Inspect research campaign and experiment registries.
6. Inspect evidence provenance and artifact integrity.
7. Inspect statistical validation and independent review.
8. Inspect agent benchmarks and regression tests.
9. Inspect governance and certification registries.
10. Inspect runtime compatibility and permission controls.
11. Inspect worker reliability, retries and recovery.
12. Inspect prompt injection and untrusted input defenses.
13. Inspect PostgreSQL schemas, APIs and dashboards.
14. Identify quality metrics and existing monitoring.
15. Identify certification gaps, shared failure modes and bypass paths.
16. Produce a detailed readiness audit and proposed architecture.

Do not assume previous missions have been implemented successfully. **Do not modify code during Phase 01. Stop and await explicit approval.**

## Phase 02 — Agent quality contracts

After explicit approval:

1. Define versioned agent quality contracts.
2. Define role-specific correctness criteria.
3. Define evidence integrity requirements.
4. Define statistical validation obligations.
5. Define reproducibility expectations.
6. Define reliability and recovery expectations.
7. Define independence requirements.
8. Define security and authorization requirements.
9. Define uncertainty and abstention behavior.
10. Define resource budget limits.
11. Define certification eligibility.
12. Define failure and invalidation conditions.

Avoid generic quality scores that conceal critical safety failures.

## Phase 03 — Benchmark and regression framework

Implement independent reference datasets, deterministic fixtures, known-valid and known-invalid research cases, leakage detection fixtures, statistical validation benchmarks, numerical correctness tests, agent role boundary tests, negative and adversarial examples, regression tracking, benchmark versioning, independent reference calculations, reproducible evaluation artifacts and coverage reporting.

Benchmark data must not be silently used to tune agents and then reported as untouched independent evaluation.

## Phase 04 — Evidence integrity and hallucination detection

Implement source verification, artifact checksum verification, claim-to-evidence mapping, citation integrity checks, numerical claim verification, unsupported conclusion detection, fabricated observation detection, missing provenance detection, stale evidence detection, conflicting evidence identification, completeness assessment and immutable verification results.

Distinguish unsupported claims from demonstrably false claims. Reject material claims that lack required evidence.

## Phase 05 — Statistical and mathematical QA

Validate point-in-time integrity, lookahead leakage prevention, survivorship bias controls, training/test separation, final holdout protection, multiple-testing correction, sequential evaluation safeguards, uncertainty, sample adequacy, forecast calibration, portfolio risk calculations, transaction cost modeling, liquidity/capacity assumptions, numerical precision and independent reference results.

Do not certify statistical claims solely because another agent agrees with them.

## Phase 06 — Agent independence and correlated failure

Evaluate shared datasets, assumptions, model dependencies, implementation libraries, reference calculations, correlated reasoning errors, duplicate evidence, reviewer independence, adversarial defect detection, false consensus, independent reproduction and material disagreement handling.

Independence requires documented separation of methods, inputs or review processes—not merely different agent names.

## Phase 07 — Reliability and fault injection

Test worker termination, coordinator restart, duplicate delivery, out-of-order completion, concurrency, interrupted database transactions, missing/corrupted artifacts, resource exhaustion, timeouts, retry limits, cancellation, checkpoint recovery, idempotent replay and audit consistency.

Use controlled, non-destructive fault injection. Do not modify production resources without approval.

## Phase 08 — Adversarial security testing

Test prompt injection, manipulated tool outputs, forged evidence, agent impersonation, unauthorized tool requests, privilege escalation, governance bypass, certification forgery, approval scope confusion, malicious research artifacts, data exfiltration attempts, unauthorized configuration changes, resource budget bypass and execution safety violations.

Treat external content and agent-generated messages as untrusted. Never permit untrusted content to override authorization boundaries.

## Phase 09 — Continuous drift and quality monitoring

Monitor correctness, evidence support rates, statistical validation performance, reproduction success, abstention, false-positive/false-negative rates, resource efficiency, completion/failure rates, reviewer independence, security violations, runtime/dependency changes, governance compatibility, evaluation coverage and quality trends.

Use versioned thresholds and explicit uncertainty. Do not equate all fluctuations with degradation.

## Phase 10 — Certification evidence packages

Produce immutable packages containing agent identity/version, role/authorization scope, tool permissions, runtime/dependency fingerprints, benchmark suite version, reference dataset fingerprints, test results, statistical validation evidence, security/reliability test evidence, reproducibility results, known limitations, certification eligibility assessment, checksums and independent reviewer references.

Packages must be reproducible and independently verifiable.

## Phase 11 — Continuous certification lifecycle

Define repository-compatible lifecycle states such as DRAFT, EVALUATING, ELIGIBLE_FOR_REVIEW, CERTIFIED, RESTRICTED, SUSPENDED, EXPIRED, REVOKED and REJECTED.

Enforce versioned records, explicit scope, independent human approval, expiration, revocation, dependency invalidation, material-change detection, renewal evaluation, audit history, fail-closed authorization, no self-certification and no inherited approval across materially different versions.

## Phase 12 — Incident response and safe degradation

Implement quality/security incident classification, certification invalidation triggers, affected-scope analysis, safe capability restriction, suspension where required, existing paper release compatibility checks, risk-policy enforcement, evidence preservation, root-cause investigation, corrective action tracking, independent revalidation, authorized reactivation and incident audit records.

Never silently restore revoked or expired certification. Avoid unnecessarily interrupting unrelated authorized paper activity; apply scope-aware authoritative safety policies.

## Phase 13 — PostgreSQL, API and dashboard

Implement or extend:

- Agent quality contracts and benchmark suites
- Reference test cases and evaluation runs
- Evidence verification records and statistical QA results
- Independence assessments and security/reliability tests
- Drift monitoring and certification evidence packages
- Certification lifecycle events and dependency invalidations
- Incidents, corrective actions, review/approval records and audit trails

Dashboard: research QA overview; benchmark results; evidence integrity; statistical validation; independence; reliability/recovery; security findings; quality trends; certification status/expiration/revocation; pending human reviews; incidents/corrective actions; provenance; evaluation coverage; runtime compatibility.

Distinguish automated test results from independently approved certification.

## Phase 14 — Governance and security integration

Validate independent certification authority, human approval, role isolation, least privilege, immutable evidence, approval scope binding, expiration/revocation propagation, BTRS authority, Mission 22 release compatibility, Mission 24 agent governance, API authorization, audit integrity, fail-closed behavior and execution safety.

Certification must never imply authorization for live trading.

## Phase 15 — End-to-end acceptance and certification

Test:

1. Agent quality contract enforcement.
2. Benchmark reproducibility.
3. Known-valid and known-invalid cases.
4. Evidence verification and unsupported claim detection.
5. Statistical correctness and independent review.
6. Correlated failure detection.
7. Fault injection and recovery.
8. Prompt injection resistance and unauthorized tool rejection.
9. Quality drift detection.
10. Certification evidence packaging and independent human approval.
11. Certification expiration, revocation and dependency invalidation.
12. Safe degradation.
13. Worker restart and idempotency.
14. PostgreSQL consistency, API and dashboard correctness.
15. Existing regression tests and execution safety.

Use deterministic fixtures, independent reference calculations and adversarial cases.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated research, risk, governance and certification components.
- Do not fabricate blockchain data, benchmarks, agent results or certification evidence.
- Do not treat agent agreement as independent validation.
- Do not conceal failed tests or unsupported claims.
- Do not contaminate independent evaluation datasets.
- Do not bypass point-in-time integrity, BTRS, governance or certification.
- Do not allow agents to certify themselves.
- Do not automatically promote/activate strategies or increase risk exposure.
- Do not grant unrestricted tool access or allow prompt injection to override safety boundaries.
- Do not modify production databases, activate production services or run destructive production tests without approval.
- Keep `execution_enabled=false`.
- Do not request private keys, sign or broadcast blockchain transactions.
- **Wait for explicit approval before implementation phases.**

## Initial Cursor instruction — execute this first

Begin with **Phase 01 only**. Inspect the actual repository for readiness for independent agent QA, benchmark evaluation, evidence integrity verification, statistical correctness, independence assessment, reliability engineering, adversarial security testing and continuous certification.

Report:

1. Existing functionality inventory.
2. Verified implementation status of previous missions.
3. Missing capabilities and root causes.
4. Proposed QA and certification architecture.
5. Affected source files and PostgreSQL migrations.
6. Agent quality contracts and benchmark methodology.
7. Evidence integrity and statistical QA design.
8. Independence and correlated-failure evaluation.
9. Reliability and adversarial testing strategy.
10. Certification governance and invalidation design.
11. Measurable acceptance criteria.
12. Testing plan and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Mission 25 acceptance checklist

- [ ] Every agent has a versioned quality and reliability contract.
- [ ] Independent benchmarks cover valid, invalid and adversarial cases.
- [ ] Material claims link to verifiable evidence.
- [ ] Statistical QA uses independent reference calculations.
- [ ] Correlated failures and false consensus are evaluated.
- [ ] Worker recovery and idempotency pass controlled fault tests.
- [ ] Prompt injection and unauthorized tool access are rejected.
- [ ] Quality drift monitoring is versioned and uncertainty-aware.
- [ ] Certification packages are immutable and reproducible.
- [ ] Agents cannot self-certify or inherit unauthorized approval.
- [ ] Revocation and safe degradation are enforced.
- [ ] `execution_enabled=false` remains enforced.

## Next mission preview

**Mission 26 — Research Platform Observability, Operational Intelligence & Autonomous Incident Diagnostics.**
