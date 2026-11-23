# MISSION 38 — Independent Security, Governance & Adversarial System Acceptance Certification

**Bittensor TAO ↔ Alpha Quantitative Trading Platform**  
**Mission 38 of 40 — Proposed roadmap**

## Mission purpose

Establish an independent, evidence-based security, governance, adversarial resilience, and system safety acceptance framework. Following Mission 36 (full-system integration) and Mission 37 (operational reliability), determine whether security controls, risk authority, research governance, data integrity, and execution safety resist unauthorized actions, compromised components, malicious inputs, and realistic failures.

This is a proposed specification, **not** a claim that earlier missions are implemented. Cursor must audit the actual repository first.

**Non-negotiable:** `execution_enabled=false`; no private keys, transaction signing, broadcasting, live orders, live-money trading, autonomous strategy activation, agent self-approval, risk escalation, or governance bypass.

## 1. Objectives

- Independent full-platform security assessment and threat modeling.
- Zero-trust service and agent authorization, least privilege, separation of duties.
- BTRS risk authority and human approval non-bypassability.
- Certified blockchain data integrity, point-in-time correctness, and research evidence lineage.
- PostgreSQL, API, application, dependency, build, configuration, and secret security.
- BTPS virtual ledger, portfolio integrity, and BTES unsigned-only execution boundary.
- Security monitoring, incident containment, forensic evidence, and recovery.
- Controlled adversarial testing, independent remediation verification, certification and revocation.

## 2. Architecture and authority

```text
External inputs: blockchain RPC / market data / API users / operators / research agents
                                  |
                Authentication, validation, provenance
                                  |
       +--------------------------+--------------------------+
       |                          |                          |
 BTIS / BTAS / BTSS       BTBS / BTRS / BTPS / BTES    Research agents / reviews
  Data and signals        Risk and paper-only state   Human-governed lifecycle
       +--------------------------+--------------------------+
                                  |
         Mission 38 independent security acceptance framework
   Threat models | permissions | adversarial tests | evidence integrity
   incident containment | remediation | independent certification
                                  |
           Certified PAPER-ONLY safety boundary; no live execution
```

The authoritative application, database, infrastructure, BTRS, and human governance layers enforce security. Dashboards and agents cannot become alternative approval authorities.

## 3. Fifteen development phases

| Phase | Name | Outcome |
|---|---|---|
| 01 | Repository, Security & Governance Readiness Audit | Verify actual controls, dependencies, findings and gaps; **audit only** |
| 02 | Threat Modeling & Attack-Surface Inventory | Versioned assets, trust boundaries, actors, attack paths |
| 03 | Identity, Authentication & Zero-Trust Authorization | Least-privilege human/service/agent access |
| 04 | Research Agent Security & Separation of Duties | Prevent self-approval, escalation, unauthorized actions |
| 05 | BTRS Risk Authority & Governance Non-Bypassability | Prove all risk and approval gates are enforced |
| 06 | Blockchain Data & Research Evidence Integrity | Protect provenance, historical correctness, certification lineage |
| 07 | API, PostgreSQL & Application Security | Validate input, access, transactions and audit protection |
| 08 | Supply Chain, Secrets & Environment Security | Verify builds, dependencies, config and runtime guards |
| 09 | Paper Ledger, Portfolio & Execution Boundary Safety | Protect virtual accounting; prohibit signing/broadcasting |
| 10 | Security Monitoring, Detection & Incident Containment | Detect abuse, contain incidents, preserve evidence |
| 11 | Independent Adversarial Testing & Fault Injection | Controlled, authorized isolated abuse tests |
| 12 | Vulnerability Remediation & Independent Verification | Track, fix, re-test and independently review findings |
| 13 | PostgreSQL, API & Security Certification Dashboard | Persist evidence, findings, controls and reviews |
| 14 | Continuous Security Governance & Recertification | Change-triggered invalidation and independent renewal |
| 15 | Independent Full-System Security Acceptance | Reproducible paper-only security certification |

## 4. Security acceptance lifecycle

1. Audit actual security posture and dependency implementation.
2. Model assets, threat actors, trust boundaries and realistic attack paths.
3. Define negative tests for security, data, risk, approvals and execution boundaries.
4. Execute **authorized, isolated** adversarial tests.
5. Remediate findings and independently verify fixes and regression coverage.
6. Verify containment, human governance, and evidence preservation.
7. Issue scoped, independently reviewed certification only on sufficient evidence.
8. Monitor, revoke and recertify after relevant changes, incidents or expiration.

## 5. Required security invariants

| Invariant | Evidence |
|---|---|
| `execution_enabled=false` | Configuration, runtime guards, negative tests |
| No signing or broadcasting | Static review, interface review, isolated boundary tests |
| BTRS non-bypassability | Direct-call, concurrent and cross-module rejection tests |
| Agents cannot self-approve or self-certify | Identity and separation-of-duties tests |
| Human approvals cannot be forged or replayed | Scope, expiry, revocation and replay tests |
| Research and chain data cannot silently change | Fingerprints, correction history and provenance |
| Revoked evidence cannot remain certified | Dependency invalidation and fail-closed tests |
| Paper ledger business effects cannot duplicate | Idempotency, concurrency, reconciliation |
| Secrets and sensitive information remain protected | Least privilege, access audits, secret scanning |
| Incidents cannot silently resume unsafe workflows | Containment, recovery approval, recertification |

No test can prove universal security. Every certificate must state scope, evidence, residual risk, untested assumptions and expiry.

## 6. Finding severity and acceptance

- **Critical:** execution boundary bypass, BTRS bypass, unauthorized signing path, systemic privilege escalation — blocks acceptance until independently remediated.
- **High:** approval forgery, major integrity compromise, unauthorized strategy activation — blocks affected certification until independently remediated.
- **Medium:** bounded permission weakness, audit gap, availability weakness — remediate or use explicitly approved time-bounded exception where policy permits.
- **Low:** minor hardening/documentation gap — track with owner and review deadline.

**No exception** permits live execution, BTRS bypass, agent self-approval, or weakened mandatory execution safety.

---

# CURSOR AGENT MASTER DEVELOPMENT PROMPT

## Role

Act as a principal Bittensor blockchain security engineer, Python application security architect, PostgreSQL security engineer, quantitative trading risk governance specialist, zero-trust architect, research agent security engineer, secure software supply-chain specialist, incident response architect, adversarial testing specialist, independent security assessor, and operational certification reviewer.

## Primary objective

Design and integrate a comprehensive independent security assessment, governance non-bypassability, adversarial resilience, vulnerability remediation, and full-system safety acceptance framework into the existing Bittensor TAO ↔ Alpha quantitative trading platform.

Independently validate authentication, authorization, research agent permissions, BTRS authority, human approval integrity, blockchain data provenance, research evidence immutability, paper-trading ledger correctness, execution-disabled enforcement, incident containment, and security certification.

Integrate with BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, PostgreSQL, APIs, research agents, monitoring, security and release governance **where these capabilities actually exist**. Never assume previous mission specifications were implemented.

## Phase 01 — Repository, security and governance readiness audit

**AUDIT ONLY. DO NOT MODIFY CODE. WAIT FOR EXPLICIT USER APPROVAL.**

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 01–37 specifications **and actual implementation evidence**.
4. Inventory service identities, users, roles and permission boundaries.
5. Inspect authentication, authorization and session handling.
6. Inspect research agent identities, scopes and approval restrictions.
7. Inspect BTRS policy enforcement and governance decision paths.
8. Inspect human approval, certification and revocation workflows.
9. Inspect blockchain data provenance, finality and historical integrity.
10. Inspect strategy evidence, versioning and point-in-time correctness.
11. Inspect BTPS virtual ledger and portfolio accounting safeguards.
12. Inspect BTES unsigned execution boundaries and runtime guards.
13. Inspect API, PostgreSQL, secrets and environment security.
14. Inspect dependencies, build artifacts and supply-chain controls.
15. Inspect logging, monitoring, incident response and forensic evidence.
16. Inspect existing security tests, threat models and vulnerability findings.
17. Inspect release, recovery and operational certification controls.
18. Identify security gaps, root causes, affected components and acceptance risks.
19. Produce a detailed readiness audit and proposed assessment plan.

## Phase 02 — Threat modeling and attack-surface inventory

**Only after explicit Phase 01 approval.**

1. Inventory critical assets.
2. Identify trust boundaries.
3. Identify threat actors and capabilities.
4. Inventory external entry points.
5. Inventory internal service interfaces.
6. Model blockchain RPC threats.
7. Model market data manipulation.
8. Model API abuse paths.
9. Model research agent misuse.
10. Model approval and certification forgery.
11. Model database and audit integrity attacks.
12. Model dependency and build compromise.
13. Model execution boundary violations.
14. Prioritize threats by impact and likelihood.
15. Produce versioned threat model evidence.

Use realistic, documented assumptions.

## Phase 03 — Identity, authentication and zero-trust authorization

1. Canonical service identities.
2. Human user identities.
3. Agent identities.
4. Role and permission registry.
5. Least-privilege enforcement.
6. Service-to-service authentication.
7. API authorization.
8. Privileged operation controls.
9. Permission scope validation.
10. Session and token expiration.
11. Credential revocation.
12. Unauthorized request rejection.
13. Identity audit events.
14. Independent authorization testing.
15. Versioned access-control evidence.

Do not create unrestricted administrative bypass paths.

## Phase 04 — Research agent security and separation of duties

1. Agent identity verification.
2. Task authorization.
3. Experiment scope limits.
4. Resource limits.
5. Tool permission boundaries.
6. Research evidence provenance.
7. Reviewer independence.
8. Self-certification rejection.
9. Self-approval rejection.
10. Unauthorized strategy activation rejection.
11. Unauthorized portfolio allocation rejection.
12. Agent prompt-injection resilience.
13. Agent activity audit logs.
14. Independent agent security tests.
15. Agent governance certification evidence.

Agents may propose actions but must not approve themselves.

## Phase 05 — BTRS risk authority and governance non-bypassability

1. Canonical risk decision authority.
2. Risk policy version binding.
3. Strategy eligibility checks.
4. Portfolio risk checks.
5. Paper action authorization.
6. Approval scope verification.
7. Expired approval rejection.
8. Revoked approval rejection.
9. Stale risk state rejection.
10. Direct-call bypass prevention.
11. Concurrent decision consistency.
12. Risk escalation rejection.
13. Governance audit trails.
14. Independent non-bypassability tests.
15. Risk authority certification evidence.

BTRS remains authoritative throughout the platform.

## Phase 06 — Blockchain data and research evidence integrity

1. Canonical chain provenance.
2. Finality checks.
3. Reorganization handling.
4. Source reconciliation.
5. Dataset fingerprints.
6. Historical availability timestamps.
7. Feature lineage.
8. Signal lineage.
9. Strategy version integrity.
10. Research experiment provenance.
11. Certification dependency tracking.
12. Correction history.
13. Revocation propagation.
14. Independent data integrity tests.
15. Immutable evidence audit history.

Do not permit future-known data to influence historical decisions.

## Phase 07 — API, PostgreSQL and application security

1. API input validation.
2. Authentication enforcement.
3. Authorization enforcement.
4. Query parameterization.
5. Database privilege separation.
6. Transaction integrity.
7. Sensitive data access controls.
8. Audit record protection.
9. Migration security checks.
10. Rate limiting where appropriate.
11. Error disclosure controls.
12. Secure serialization.
13. Security regression tests.
14. Independent application security review.
15. Application security evidence.

Do not run destructive tests against production databases.

## Phase 08 — Supply chain, secrets and environment security

1. Dependency inventory.
2. Dependency integrity checks.
3. Vulnerability assessment.
4. Build artifact fingerprinting.
5. Reproducible build verification where feasible.
6. Environment isolation.
7. Secret exposure scanning.
8. Credential access restrictions.
9. Configuration validation.
10. Execution-disabled enforcement.
11. Release provenance.
12. Rollback integrity.
13. Security policy checks.
14. Independent supply-chain validation.
15. Supply-chain certification evidence.

Do not introduce private-key handling or live trading dependencies.

## Phase 09 — Paper ledger, portfolio and execution boundary safety

1. BTPS virtual ledger integrity.
2. Virtual TAO balance reconciliation.
3. Virtual Alpha position reconciliation.
4. Paper action authorization.
5. Idempotent business effects.
6. Concurrent ledger protection.
7. Portfolio exposure controls.
8. Capital budget enforcement.
9. Risk policy compatibility.
10. Unsigned execution readiness boundaries.
11. Signing path absence verification.
12. Broadcasting path absence verification.
13. Execution-disabled runtime tests.
14. Independent trading safety validation.
15. Immutable execution safety evidence.

No live blockchain transactions are permitted.

## Phase 10 — Security monitoring, detection and incident containment

1. Security event logging.
2. Authentication failure monitoring.
3. Authorization violation monitoring.
4. Agent permission violation monitoring.
5. Risk bypass attempt monitoring.
6. Data integrity incident detection.
7. Ledger integrity incident detection.
8. Certification revocation alerts.
9. Execution safety alerts.
10. Incident severity classification.
11. Containment procedures.
12. Forensic evidence preservation.
13. Human escalation requirements.
14. Independent incident response testing.
15. Security incident audit history.

Missing telemetry must not be classified as healthy.

## Phase 11 — Independent adversarial testing and fault injection

Test in **isolated, authorized environments**:

1. Unauthorized API access.
2. Role escalation attempts.
3. Agent self-approval attempts.
4. Agent prompt-injection scenarios.
5. Forged research evidence.
6. Tampered strategy versions.
7. Expired approval replay.
8. Revoked certification reuse.
9. BTRS bypass attempts.
10. Duplicate paper actions.
11. Concurrent ledger manipulation attempts.
12. Malformed blockchain observations.
13. Stale data injection.
14. Unsafe configuration changes.
15. Secret exposure detection.
16. Compromised dependency simulations.
17. Monitoring outage.
18. Incident containment failure.
19. Recovery authorization bypass.
20. Execution safety boundary violations.

Do not perform unauthorized external penetration testing.

## Phase 12 — Vulnerability remediation and independent verification

1. Finding registry.
2. Severity classification.
3. Evidence preservation.
4. Root-cause analysis.
5. Affected component mapping.
6. Remediation ownership.
7. Remediation proposals.
8. Fix verification.
9. Regression testing.
10. Dependency impact analysis.
11. Risk acceptance controls.
12. Exception expiration.
13. Independent reviewer approval.
14. Certification impact evaluation.
15. Immutable remediation history.

Critical execution safety and risk governance violations block acceptance.

## Phase 13 — PostgreSQL, API and security certification dashboard

Implement or extend, only after auditing existing schemas and contracts:

- Security asset registry and threat model versions.
- Trust boundary inventory and security control registry.
- Identity and permission records, authorization test results.
- Agent security assessments and BTRS bypass test results.
- Data integrity and research evidence records.
- API/database security assessments.
- Supply-chain findings and secret exposure assessments.
- Paper ledger security results and execution safety verification.
- Security incidents, vulnerability findings, remediation records.
- Independent reviewer decisions, security certifications, expiry/revocation, audit history.

Dashboard views: overall posture; threat model coverage; critical assets; authorization health; agent governance; BTRS verification; research/blockchain evidence integrity; API/database security; dependency and secret health; paper ledger security; execution-disabled verification; incidents; vulnerabilities; remediation; independent certification; audit evidence.

Clearly distinguish security certification from live trading authorization.

## Phase 14 — Continuous security governance and recertification

1. Security certification registry.
2. Certification scope binding.
3. Repository revision binding.
4. Configuration fingerprint binding.
5. Dependency version binding.
6. Threat model version binding.
7. Risk policy binding.
8. Data certification dependencies.
9. Security finding dependencies.
10. Certification expiration.
11. Certification revocation.
12. Change-triggered recertification.
13. Incident-triggered recertification.
14. Independent reviewer authorization.
15. Immutable certification audit history.

A stale security certification must not remain valid.

## Phase 15 — Independent full-system security acceptance

Verify with reproducible evidence and independent review:

1. Threat model completeness.
2. Authentication and authorization.
3. Service identity boundaries.
4. Research agent permissions.
5. Independent reviewer separation.
6. BTRS non-bypassability.
7. Human approval integrity.
8. Blockchain data integrity.
9. Research evidence provenance.
10. Point-in-time correctness.
11. API and PostgreSQL security.
12. Dependency and supply-chain integrity.
13. Secret and environment controls.
14. BTPS virtual ledger integrity.
15. Portfolio risk controls.
16. Execution-disabled enforcement.
17. Security monitoring.
18. Incident containment.
19. Vulnerability remediation.
20. Continuous certification.
21. Existing regression tests.
22. Independent acceptance evidence.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse verified modules, interfaces, security controls and governance systems.
- Do not assume previous missions are implemented.
- Do not fabricate findings, test results, remediation or certifications.
- No point-in-time leakage or silent alteration of financial/research evidence.
- No duplicate paper-trading business effects.
- No BTRS bypass, agent self-approval, agent self-certification, or autonomous activation.
- No automatic increase of risk exposure or ignoring revoked certifications.
- No unauthorized production changes, destructive production tests, or external penetration testing.
- Missing telemetry is not healthy.
- **Keep `execution_enabled=false`; never request private keys, sign, broadcast or trade live.**
- **Phase 01 is audit-only. Wait for explicit approval before modifying code.**

## Initial Cursor instruction — execute Phase 01 only

Inspect the actual repository for readiness in independent security assessment, threat modeling, zero-trust authorization, agent governance, BTRS non-bypassability, blockchain data integrity, research evidence protection, API/PostgreSQL security, supply-chain assurance, paper ledger integrity, execution safety, incident containment, remediation verification and continuous security certification.

Deliver:

1. Existing security functionality inventory.
2. Verified implementation status of previous missions.
3. Missing security controls and root causes.
4. Proposed threat model and security architecture.
5. Affected source files and PostgreSQL migrations.
6. Identity, authorization and agent permission design.
7. BTRS and human governance non-bypassability plan.
8. Data, research evidence and paper ledger integrity safeguards.
9. API, database, dependency and secrets security approach.
10. Execution-disabled enforcement and validation methodology.
11. Adversarial testing and incident containment plan.
12. Vulnerability remediation and independent review workflow.
13. Continuous certification and revocation methodology.
14. Measurable acceptance criteria.
15. Recommended implementation sequence.

**STOP after the audit. Do not modify code until the user explicitly approves the implementation plan.**

---

## Mission 38 acceptance checklist

- [ ] Actual repository and previous mission implementation independently audited.
- [ ] Threat models cover critical assets, trust boundaries and realistic abuse paths.
- [ ] Authentication and authorization enforce least privilege across services and agents.
- [ ] Agents cannot self-approve, self-certify or activate strategies.
- [ ] BTRS cannot be bypassed through alternative application paths.
- [ ] Blockchain data and research evidence maintain provenance and integrity.
- [ ] API, PostgreSQL, dependency and environment security controls tested.
- [ ] BTPS virtual ledger and portfolio integrity withstand authorized adversarial tests.
- [ ] Execution-disabled enforcement prohibits signing, broadcasting and live orders.
- [ ] Security incidents trigger authorized containment and preserve evidence.
- [ ] Critical/high acceptance-blocking findings independently remediated.
- [ ] Security certification is reproducible, scoped, revocable and paper-only.

## Next mission

**Mission 39 — Final Platform Acceptance Testing, Independent Evidence Consolidation & Release Candidate Certification.** Consolidate integration, reliability, security, governance, strategy lifecycle and paper-trading evidence; resolve acceptance gaps; certify a frozen release candidate. Proposed roadmap concludes with **Mission 40 — Final System Acceptance & Project Closure**.
