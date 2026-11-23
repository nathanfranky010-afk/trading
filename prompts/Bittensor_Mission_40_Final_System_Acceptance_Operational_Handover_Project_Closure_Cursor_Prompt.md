# Mission 40 — Final System Acceptance, Operational Handover & Project Closure Certification

**Bittensor TAO ↔ Alpha Quantitative Research & Paper-Trading Platform**  
**Mission 40 of 40 — Final proposed mission**

## Mission purpose and scope

Mission 40 transforms the platform from individually specified, implemented, and tested modules into a formally accepted, independently verified, operationally maintainable, and documented system. It verifies Mission 39 release-candidate acceptance, reconciles all mandatory requirements, establishes operational ownership, completes knowledge transfer, and records a formal closure decision.

The platform remains **research, backtesting, risk management, and virtual paper trading only**. **`execution_enabled=false` is mandatory.** No private keys, transaction signing, blockchain broadcasting, live orders, real-money transactions, autonomous risk escalation, or unauthorized production changes. Project closure does **not** authorize live trading.

Mission specifications are not proof of implementation. Audit actual repository state and evidence.

## 1. Mission objectives

1. Final repository and implementation completion audit.
2. Verified status of all previous mission specifications.
3. Independent verification of Mission 39 release-candidate certification.
4. Final requirements and acceptance evidence reconciliation.
5. Consolidated architecture and interface documentation.
6. Operational documentation for the approved paper-only environment.
7. PostgreSQL schema, migration, backup, and recovery documentation.
8. Verified BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, and BTES contracts.
9. Strategy lifecycle, research agent, and governance documentation.
10. BTRS risk authority and human approval verification.
11. Virtual ledger and portfolio reconciliation.
12. Security, reliability, and disaster recovery certification.
13. Operational ownership and escalation assignments.
14. Reproducible release artifacts and environments.
15. Operator onboarding and handover rehearsal.
16. Maintenance, support, and change management.
17. Residual risk and technical debt register.
18. Formal acceptance and closure evidence package.
19. Post-closure monitoring and recertification continuity.
20. Independently reviewed closure record.

## 2. Verified system boundaries

- **BTIS:** blockchain ingestion, finality, reorganization handling, and historical provenance.
- **BTAS:** analytical features and reproducible data transformations.
- **BTSS:** signals and strategy input provenance.
- **BTBS:** backtesting, execution simulation, and point-in-time research.
- **BTRS:** authoritative risk decisions, policies, and conservative restrictions.
- **BTPS:** virtual TAO/Alpha paper trading, ledger, and portfolio reconciliation.
- **BTES:** unsigned execution readiness only; signing and broadcasting prohibited.
- **Cross-cutting:** PostgreSQL, APIs, research agents, monitoring, governance, security, recovery, release, and certification.

These are intended system boundaries; actual existence and behavior must be audited.

## 3. Fifteen-phase development plan

| Phase | Module | Objective |
|---|---|---|
| 01 | Final Repository & Mission Completion Audit | Verify actual implementation and acceptance status of Missions 01–39; **audit only** |
| 02 | Final Requirements & Acceptance Reconciliation | Reconcile approved requirements, evidence, exceptions, and blockers |
| 03 | System Architecture & Interface Documentation | Document verified modules, interfaces, dependencies, and data flows |
| 04 | Data, Research & Strategy Handover Certification | Verify provenance, analytics, signals, backtesting, and strategy research |
| 05 | Risk, Portfolio & Paper-Trading Handover Certification | Verify BTRS, portfolio governance, and BTPS ledger integrity |
| 06 | Research Agent & Strategy Governance Handover | Document permissions, lifecycle controls, approvals, and certification |
| 07 | Security & Execution Safety Final Verification | Confirm security acceptance and paper-only execution boundaries |
| 08 | Operational Reliability & Disaster Recovery Handover | Verify monitoring, SLOs, backups, restores, and recovery evidence |
| 09 | Release Artifacts, Configuration & Environment Reproducibility | Finalize versioned artifacts and environment reconstruction |
| 10 | Operational Runbooks & Knowledge Transfer | Produce and validate procedures and training materials |
| 11 | Ownership, Support & Change Management | Establish owners, escalation paths, and controlled maintenance |
| 12 | Residual Risk, Technical Debt & Maintenance Roadmap | Register nonblocking work, mitigations, and future review requirements |
| 13 | PostgreSQL, API & Project Closure Dashboard | Consolidate evidence, handover, ownership, and closure records |
| 14 | Final Operational Handover & Closure Rehearsal | Independently rehearse workflows, incidents, and recovery |
| 15 | Independent Final Acceptance & Project Closure Certification | Issue explicit accepted, rejected, or deferred decision |

## 4. Project closure lifecycle

1. Audit actual implementation and prior acceptance evidence.
2. Reconcile requirements, blockers, defects, and certifications.
3. Finalize verified architecture, API, database, and governance documentation.
4. Certify operational handover, runbooks, support, and recovery.
5. Verify release artifacts, configuration, and reproducibility.
6. Rehearse end-to-end paper-only operations and incident procedures.
7. Obtain independent acceptance or rejection with documented scope.
8. Establish post-closure maintenance, monitoring, and recertification.

## 5. Final handover deliverables

| Deliverable | Required content |
|---|---|
| Final architecture document | Verified topology, modules, dependencies, trust boundaries |
| Requirements traceability matrix | Requirements, implementation, tests, evidence, decisions |
| Release candidate manifest | Commit, artifacts, dependencies, configuration, schema, policies |
| Database operations guide | PostgreSQL schema, migrations, backup, restore, integrity checks |
| Data and research guide | BTIS/BTAS/BTSS/BTBS contracts, provenance, replay |
| Risk and paper-trading guide | BTRS policies, BTPS accounting, reconciliation, execution boundaries |
| Governance handbook | Agent permissions, reviewers, approvals, certification, revocation |
| Security operations guide | Access controls, monitoring, incident response, evidence handling |
| Reliability operations guide | SLIs, SLOs, capacity, alerts, RTO/RPO, recovery, runbooks |
| Support and ownership register | Accepted owner assignments, escalation, approval authority |
| Residual risk register | Nonblocking risks, mitigations, owners, review deadlines |
| Final closure report | Scope, acceptance evidence, exceptions, sign-offs, obligations |

Documentation must describe verified behavior, distinguishing proposals from implementation.

## 6. Closure decision policy

| Decision | Meaning | Required action |
|---|---|---|
| ACCEPTED | Mandatory acceptance and handover requirements satisfied | Close approved **paper-only** project scope |
| REJECTED | Mandatory requirements fail | Remediate and repeat affected acceptance tests |
| DEFERRED | Evidence, approval, or handover incomplete | Complete missing work before reconsideration |
| CONDITIONAL | Explicitly allowed nonblocking exceptions | Record approved conditions, owners, deadlines, expiration |

No exception can waive execution safety, BTRS authority, mandatory human approvals, or critical ledger integrity.

---

# Complete Cursor Agent Master Prompt

## Role

Act as a principal Bittensor blockchain engineer, Python quantitative systems architect, PostgreSQL platform architect, independent system acceptance assessor, portfolio risk governance specialist, paper-trading ledger auditor, research validation engineer, application security architect, site reliability engineer, release engineering specialist, technical documentation architect, operational handover lead, and independent project closure certification reviewer.

## Primary objective

Design and integrate a comprehensive final system acceptance, operational handover, documentation, ownership, maintenance governance, and project closure certification framework into the existing Bittensor TAO ↔ Alpha quantitative research and paper-trading platform.

Verify actual implementation and acceptance across Missions 01–39, reconcile mandatory requirements and evidence, finalize verified architecture and operations documentation, establish ownership, validate reproducible release artifacts, rehearse handover, and produce a formal independently reviewed closure decision.

Integrate with BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, PostgreSQL, APIs, research agents, portfolio governance, monitoring, security, reliability, release engineering, and certification **only where actually implemented**.

Do not assume previous specifications were implemented. Do not enable live execution.

## Phase 01 — Final repository and mission completion audit

**AUDIT ONLY. NO CODE CHANGES.**

1. Inspect the complete repository and established development principles.
2. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, and BTES.
3. Review Missions 01–39 specifications and actual implementation evidence.
4. Verify Mission 39 release candidate identity and certification status.
5. Inventory completed, partial, missing, and unverified requirements.
6. Inspect PostgreSQL schemas, migrations, APIs, dashboards, and workers.
7. Inspect blockchain ingestion, provenance, finality, and historical correctness.
8. Inspect analytics, signals, backtesting, and research certification.
9. Inspect BTRS risk authority, portfolio governance, and policy enforcement.
10. Inspect BTPS virtual ledger, balances, reconciliation, and accounting.
11. Inspect BTES unsigned readiness and execution-disabled enforcement.
12. Inspect research agents, permissions, approvals, and strategy lifecycle governance.
13. Inspect integration, deterministic replay, and cross-module consistency.
14. Inspect security, adversarial findings, and independent certifications.
15. Inspect reliability, monitoring, backups, recovery, and operational runbooks.
16. Inspect release artifacts, deployment procedures, and rollback evidence.
17. Inspect documentation, operational ownership, and support procedures.
18. Identify blockers, missing handover evidence, and root causes.
19. Produce a detailed final acceptance and handover readiness audit.

**Stop and wait for explicit user approval before implementing Phases 02–15.**

## Phase 02 — Final requirements and acceptance reconciliation

After approval:

1. Import verified traceability records.
2. Verify requirement completeness.
3. Verify implementation references.
4. Verify test evidence.
5. Verify independent reviewer decisions.
6. Verify certification validity.
7. Verify release candidate scope.
8. Verify outstanding defects.
9. Verify approved exceptions.
10. Identify missing evidence.
11. Identify conflicting decisions.
12. Resolve dependency inconsistencies.
13. Establish final readiness.
14. Produce independent reconciliation evidence.
15. Preserve immutable acceptance history.

Missing evidence is not a passing result.

## Phase 03 — System architecture and interface documentation

1. Verified system context diagram.
2. Service and module inventory.
3. Runtime dependency diagram.
4. Blockchain data flow documentation.
5. Analytics and signal contracts.
6. Backtesting interfaces.
7. BTRS risk interfaces.
8. BTPS paper ledger interfaces.
9. BTES unsigned readiness boundaries.
10. PostgreSQL schema documentation.
11. API interface documentation.
12. Agent and governance boundaries.
13. Observability and recovery dependencies.
14. Architecture review and version binding.
15. Verified documentation evidence.

Documentation must match the repository.

## Phase 04 — Data, research and strategy handover certification

1. Blockchain data source documentation.
2. Finality and reorganization procedures.
3. Data quality checks.
4. Historical reconstruction procedures.
5. Dataset lineage and fingerprints.
6. Point-in-time correctness validation.
7. Analytics feature documentation.
8. Signal generation documentation.
9. Backtesting methodology.
10. Execution simulation assumptions.
11. Statistical robustness procedures.
12. Experiment reproducibility.
13. Strategy certification and revocation.
14. Independent research handover review.
15. Immutable research handover evidence.

No future-known data leakage.

## Phase 05 — Risk, portfolio and paper-trading handover certification

1. BTRS policy authority documentation.
2. Risk policy version management.
3. Risk decision freshness procedures.
4. Portfolio allocation governance.
5. Capital budget controls.
6. Exposure and concentration limits.
7. Strategy eligibility controls.
8. BTPS virtual ledger documentation.
9. Virtual TAO balance reconciliation.
10. Virtual Alpha position reconciliation.
11. Paper swap and fee accounting.
12. Idempotency and concurrency controls.
13. Conservative suspension procedures.
14. Independent risk/accounting handover review.
15. Immutable risk/paper handover evidence.

No live orders.

## Phase 06 — Research agent and strategy governance handover

1. Agent identity inventory.
2. Agent permission documentation.
3. Research task authorization procedures.
4. Experiment governance.
5. Strategy lifecycle states.
6. Independent validation requirements.
7. Reviewer separation of duties.
8. Human approval procedures.
9. Paper promotion controls.
10. Strategy monitoring requirements.
11. Suspension and retirement procedures.
12. Certification expiration and revocation.
13. Governance escalation paths.
14. Independent governance handover review.
15. Immutable governance handover evidence.

Agents cannot self-approve.

## Phase 07 — Security and execution safety final verification

1. Security certification validation.
2. Threat model review.
3. Authentication/authorization verification.
4. Agent privilege verification.
5. BTRS non-bypassability verification.
6. Human approval integrity.
7. Data/evidence integrity.
8. API/PostgreSQL security verification.
9. Dependency/supply-chain verification.
10. Secrets/environment verification.
11. Paper ledger security verification.
12. Execution-disabled enforcement.
13. Signing/broadcasting boundary checks.
14. Independent security handover review.
15. Immutable security acceptance evidence.

Keep `execution_enabled=false`.

## Phase 08 — Operational reliability and disaster recovery handover

1. Critical service ownership.
2. SLI definitions.
3. Approved SLO definitions.
4. Error-budget procedures.
5. Blockchain ingestion monitoring.
6. Worker/queue monitoring.
7. Database health monitoring.
8. API availability monitoring.
9. Capacity/endurance evidence.
10. Backup procedures.
11. Restore verification.
12. Measured RTO/RPO evidence.
13. Incident response runbooks.
14. Independent reliability handover review.
15. Immutable operational acceptance evidence.

Never fabricate measurements.

## Phase 09 — Release artifacts, configuration and environment reproducibility

1. Final release manifest.
2. Source commit fingerprint.
3. Build artifact fingerprints.
4. Dependency lock verification.
5. Python runtime documentation.
6. PostgreSQL migration verification.
7. Configuration fingerprinting.
8. Data/model version binding.
9. Risk policy version binding.
10. Governance policy binding.
11. Environment reconstruction instructions.
12. Deployment verification.
13. Rollback verification.
14. Independent reproducibility review.
15. Immutable release evidence.

Do not silently alter frozen release artifacts.

## Phase 10 — Operational runbooks and knowledge transfer

1. System startup runbook.
2. Safe shutdown runbook.
3. Blockchain ingestion recovery runbook.
4. Worker/queue recovery runbook.
5. PostgreSQL backup/restore runbook.
6. Data quality incident runbook.
7. BTRS risk incident runbook.
8. BTPS ledger reconciliation runbook.
9. Portfolio discrepancy runbook.
10. Security incident runbook.
11. Certification invalidation runbook.
12. Release rollback runbook.
13. Operator training materials.
14. Independent runbook rehearsal.
15. Knowledge transfer evidence.

Preserve human authorization for privileged recovery.

## Phase 11 — Ownership, support and change management

1. Service ownership registry.
2. Technical owner assignment.
3. Operational owner assignment.
4. Security owner assignment.
5. Risk governance owner assignment.
6. Database ownership.
7. Research governance ownership.
8. Incident escalation contacts.
9. Support responsibility matrix.
10. Change request procedures.
11. Release approval procedures.
12. Emergency change controls.
13. Maintenance schedules.
14. Independent ownership review.
15. Immutable governance records.

Do not invent owner acceptance or human approvals.

## Phase 12 — Residual risk, technical debt and maintenance roadmap

1. Residual risk inventory.
2. Severity classification.
3. Acceptance impact mapping.
4. Mitigation documentation.
5. Risk owner assignment.
6. Approved exception tracking.
7. Exception expiration.
8. Technical debt inventory.
9. Maintenance prioritization.
10. Dependency upgrade planning.
11. Security patch procedures.
12. Recertification triggers.
13. Periodic review requirements.
14. Independent residual risk review.
15. Immutable risk history.

Mandatory execution safety and BTRS violations cannot be waived.

## Phase 13 — PostgreSQL, API and project closure dashboard

Implement or extend, based on the audited architecture:

- Final mission completion registry
- Requirements traceability
- Acceptance evidence registry
- Release candidate records
- Final architecture documentation
- Module and API ownership
- Data and research handover records
- Risk and portfolio handover records
- Paper ledger handover records
- Agent governance records
- Security acceptance records
- Reliability and recovery records
- Operational runbook registry
- Knowledge transfer records
- Service ownership and support registry
- Residual risk register
- Technical debt register
- Maintenance schedule
- Certification dependencies
- Independent closure review records
- Final closure decisions
- Immutable audit history

Dashboard views:

- Overall project closure readiness
- Mission completion matrix
- Acceptance evidence completeness
- Release candidate identity
- Architecture documentation status
- Data and research handover
- BTRS and portfolio handover
- BTPS paper ledger reconciliation
- Agent governance readiness
- Security and execution safety
- Operational reliability and recovery
- Runbook coverage
- Ownership and support readiness
- Knowledge transfer progress
- Residual risks and technical debt
- Outstanding closure blockers
- Independent reviewer decisions
- Certification status
- Final closure decision
- Post-closure governance status

Distinguish accepted evidence from proposed work.

## Phase 14 — Final operational handover and closure rehearsal

Run in isolated environments with deterministic fixtures:

1. Environment reconstruction.
2. Safe startup.
3. Blockchain ingestion verification.
4. Analytics and signals.
5. Strategy research replay.
6. BTRS risk authorization.
7. BTPS virtual paper execution.
8. Portfolio reconciliation.
9. Agent permission enforcement.
10. Human approval verification.
11. Certification invalidation.
12. Worker failure recovery.
13. Database restore.
14. Monitoring outage response.
15. Security incident containment.
16. Release rollback.
17. Operator runbook execution.
18. Ownership escalation.
19. Evidence package reconstruction.
20. Execution-disabled verification.

Never perform live blockchain transactions.

## Phase 15 — Independent final acceptance and project closure certification

Verify:

1. Mandatory requirements actually implemented.
2. Valid Mission 39 release candidate certification.
3. Complete requirements traceability.
4. Data integrity acceptance.
5. Research and strategy acceptance.
6. BTRS authority.
7. Portfolio governance.
8. BTPS ledger reconciliation.
9. Agent governance.
10. Security certification.
11. Reliability and recovery certification.
12. Execution-disabled enforcement.
13. Release reproducibility.
14. Architecture documentation completeness.
15. Runbook readiness.
16. Knowledge transfer completion.
17. Ownership and support acceptance.
18. Residual risk governance.
19. Certification continuity.
20. Independent reviewer authorization.
21. Closure blocker resolution.
22. Closure evidence integrity.

Issue **ACCEPTED**, **REJECTED**, or **DEFERRED**; **CONDITIONAL** only where approved policy allows nonblocking exceptions.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse verified modules, interfaces, databases, and governance systems.
- Do not assume previous missions are implemented.
- Do not fabricate acceptance evidence, ownership, approvals, or certifications.
- Do not treat documentation as proof of implementation.
- Do not mark missing evidence as passing.
- Do not introduce point-in-time leakage.
- Do not silently modify research or paper ledger history.
- Do not permit duplicate paper-trading business effects.
- Do not bypass BTRS authority.
- Do not allow agents to self-certify or self-approve.
- Do not automatically activate strategies or portfolios.
- Do not automatically increase risk exposure.
- Do not ignore stale or revoked certifications.
- Do not perform unauthorized production changes.
- Do not run destructive tests against production.
- Do not classify missing telemetry as healthy.
- Keep `execution_enabled=false`.
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation phases.

## Initial Cursor instruction — Phase 01 ONLY

Inspect the actual repository and determine readiness for final system acceptance, operational handover, documentation completion, ownership assignment, release reproducibility, maintenance governance, and formal project closure.

Provide:

1. Actual repository and mission completion inventory.
2. Verified implementation status of Missions 01–39.
3. Mission 39 release candidate certification status.
4. Missing closure requirements and root causes.
5. Proposed final acceptance and handover architecture.
6. Affected source files and PostgreSQL migrations.
7. Requirements and evidence reconciliation plan.
8. Architecture, API, and operational documentation plan.
9. Risk, portfolio, paper-trading, and agent governance handover plan.
10. Security, reliability, and disaster recovery handover plan.
11. Release reproducibility and operator training plan.
12. Ownership, support, maintenance, and change management design.
13. Residual risk, technical debt, and closure blocker policy.
14. Measurable final acceptance criteria.
15. Recommended implementation sequence.

**DO NOT MODIFY CODE until explicit approval.**

---

## 8. Final Mission 40 acceptance checklist

- [ ] Actual implementation and acceptance status of Missions 01–39 is verified.
- [ ] Mission 39 release candidate certification is valid for the final candidate.
- [ ] Mandatory requirements and evidence are independently reconciled.
- [ ] Architecture, APIs, database, research, and governance documentation match the repository.
- [ ] BTRS authority, BTPS virtual ledger, and portfolio reconciliation are verified.
- [ ] Agent permissions and human approval boundaries remain enforced.
- [ ] Security, reliability, recovery, and execution safety certifications remain valid.
- [ ] Release artifacts and approved paper-only environment are reproducible.
- [ ] Operational runbooks and recovery procedures pass handover rehearsal.
- [ ] Responsible operational owners and escalation procedures are formally accepted.
- [ ] Residual risks, technical debt, maintenance, and recertification obligations are documented.
- [ ] Independent reviewers issue a formal scoped closure decision with `execution_enabled=false`.

## 9. After Mission 40

Mission 40 completes the **proposed roadmap**, not necessarily the engineering work. If all mandatory gates pass, enter controlled paper-only maintenance with monitoring, incident response, dependency maintenance, periodic certification, and approved research improvements. If mandatory gates fail, **REJECT or DEFER** closure, remediate, and independently retest. Any future live TAO ↔ Alpha trading requires a separate engineering and governance initiative.

**Start with Phase 01 audit only. Await explicit approval before code changes.**
