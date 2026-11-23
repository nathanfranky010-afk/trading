# MISSION 28 — Quantitative Trading Platform Security Architecture, Zero-Trust Operations & Independent Safety Assurance

**Platform:** Bittensor TAO ↔ Alpha Quantitative Trading Platform  
**Status:** Proposed implementation specification; repository status unverified  
**Safety baseline:** `execution_enabled=false`; no private keys, transaction signing, broadcasting, or live-money trading.

## Role
Act as a principal Bittensor blockchain engineer, Python software architect, PostgreSQL security engineer, quantitative trading systems architect, zero-trust security architect, application security engineer, software supply-chain security specialist, multi-agent security engineer, site reliability engineer, and independent safety assurance reviewer.

## Primary objective
Design and integrate defense-in-depth security across BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES, research agents, APIs, PostgreSQL, operational recovery, and governance. Protect research evidence, paper-trading integrity, risk authority, and certification from compromised services, malicious inputs, and unauthorized changes.

**First action: Phase 01 audit only. Do not change code, configuration, migrations, or services before explicit user approval.** Verify prior missions' actual implementation instead of assuming specifications were completed.

## Target security architecture
1. Zero-trust identity and policy layer: explicit workload identities, default-deny authorization, scoped permissions, expiration, and revocation.
2. Isolated data plane (BTIS/BTAS), research plane (BTSS/BTBS/agents), control plane (BTRS/governance), and paper-only plane (BTPS/unsigned BTES).
3. Security assurance framework: threat modeling, access control, supply-chain checks, agent security, data protection, adversarial testing, incident response, independent certification.
4. Human-governed approvals, tamper-evident evidence, and fail-closed enforcement at all critical boundaries.

## Critical trust boundaries
| Boundary | Required enforcement |
|---|---|
| Blockchain RPC → BTIS | Verify chain identity, finality, provenance, malformed/inconsistent responses |
| BTIS → BTAS | Preserve historical provenance and data availability |
| BTAS → BTSS | No future-information leakage |
| BTSS → BTBS | Research proposals do not bypass validation |
| BTSS/BTBS → BTRS | Research output cannot grant risk authority |
| BTRS → BTPS | Authoritative policy governs paper decisions |
| BTPS → BTES | Simulated fills and unsigned readiness never imply transaction authority |
| Agents → Tools | Task-scoped allowlists, validated messages, least privilege |
| APIs → PostgreSQL | Authentication, object authorization, validation, restricted DB roles |
| Governance → Releases | Versioned, scoped, auditable, revocable approval |
| Recovery → Operations | Restored state cannot revive expired or revoked authority |

## Phase 01 — Repository and security readiness audit (AUDIT ONLY)
1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS and BTPS/BTES source and configuration.
2. Review established development principles and Missions 12–27 specifications and implementation evidence.
3. Inventory critical assets, services, databases, trust boundaries and data flows.
4. Audit identities, roles, authentication, authorization and privilege grants.
5. Inspect API access control, PostgreSQL roles, migrations and query safety.
6. Inspect secrets, environment variables, logs and configuration loading.
7. Inspect dependency lockfiles, builds, artifacts and supply-chain controls.
8. Inspect research-agent tool scopes, untrusted content and prompt-injection defenses.
9. Inspect RPC trust, chain identity, finalized-state handling and reorganization logic.
10. Inspect BTRS authority, BTPS virtual ledgers and BTES unsigned-only boundaries.
11. Inspect governance approvals, revocation, certification and recovery controls.
12. Inspect security telemetry, incidents, vulnerabilities and existing tests.
13. Identify root causes, bypass paths, affected files/migrations, threat priorities and implementation sequence.
14. Produce a reviewable audit report and stop for explicit approval; **do not modify code**.

## Phase 02 — Threat modeling and security requirements
1. Catalog protected assets, actors, capabilities, entry points and trust boundaries.
2. Model unauthorized access, evidence tampering, agent compromise, supply-chain compromise, governance bypass and unsafe recovery.
3. Rank threats by likelihood, impact and detectability using documented assumptions.
4. Define measurable controls, residual risk, independent review and acceptance criteria.
5. Prefer established threat-modeling methods compatible with repository conventions.

## Phase 03 — Zero-trust identity and authorization
1. Implement explicit service and workload identities; default-deny policy.
2. Enforce role separation, task-scoped agent permissions and service-to-service authorization.
3. Support permission expiration, revocation, audit and fail-closed policy evaluation.
4. Test cross-tenant/object authorization and privilege-escalation rejection.
5. Avoid unnecessary infrastructure or external dependencies.

## Phase 04 — Service isolation and network security
1. Separate data, research, risk, governance, paper trading and BTES boundaries.
2. Restrict network paths, egress and administrative access as justified.
3. Validate inter-service messages and identities.
4. Test isolation failure and prevent agents from reaching execution capabilities.
5. Document local, test and production boundary differences.

## Phase 05 — Secrets and configuration security
1. Inventory secrets without exposing their values.
2. Validate secure configuration loading, file permissions, environment separation and redaction.
3. Document rotation, access control and recovery credential handling.
4. Audit changes to security-critical flags, especially `execution_enabled`.
5. Fail closed when safety-critical configuration is missing or unverified.
6. Never request private keys.

## Phase 06 — Software supply-chain assurance
1. Inventory and pin dependencies with consistent lockfiles.
2. Evaluate vulnerability scanning, SBOMs, provenance, build integrity and CI security gates.
3. Verify artifact integrity and document update/review and exception policies.
4. Assess reproducible builds where feasible.
5. Distinguish software artifact signing from prohibited blockchain transaction signing.
6. A passing scan does not prove complete security.

## Phase 07 — Research agent and prompt-injection defense
1. Define scoped identities and tool allowlists for each agent/task.
2. Treat external documents, RPC data, tool outputs and agent messages as untrusted.
3. Validate agent messages, tool arguments and evidence provenance.
4. Test prompt injection, impersonation, privilege escalation and malicious artifacts.
5. Enforce resource budgets, human approvals and no agent self-certification.
6. Never allow untrusted text to override system authority.

## Phase 08 — Database, API and evidence security
1. Enforce PostgreSQL least-privilege roles, connection security and migration authorization.
2. Validate API authentication, object-level authorization, input handling and query safety.
3. Add bounded rate/resource limits where justified.
4. Protect research, certification, audit and ledger records with tamper-evident controls.
5. Test backup/restore access and sensitive-data redaction.
6. No production database mutations without approval.

## Phase 09 — Blockchain data and RPC trust
1. Validate chain identity, configured RPC endpoints and finalized-state semantics.
2. Detect malformed, inconsistent, missing and stale responses.
3. Preserve historical provenance, subnet metadata and reorganization handling.
4. Audit RPC configuration changes and monitor dependency health.
5. Use independent reconciliation when justified; fail safely on uncertain chain state.

## Phase 10 — Risk, paper trading and governance protection
1. Preserve BTRS as authoritative risk engine with versioned policies.
2. Enforce scoped strategy approval, paper authorization, certification and revocation.
3. Verify virtual wallet, simulated fill and ledger integrity.
4. Prevent automatic strategy activation, unauthorized risk escalation and alternate API/worker bypass.
5. Keep BTES unsigned-only and `execution_enabled=false`.

## Phase 11 — Security monitoring and incident response
1. Collect authorization, configuration, dependency, agent and governance security events.
2. Detect suspicious tool requests, audit tampering, revoked certification use and execution-state changes.
3. Preserve evidence, classify severity, assess impact and recommend bounded containment.
4. Require human authorization for recovery changes outside preapproved safety actions.
5. Integrate independent recovery verification; never log secrets.

## Phase 12 — Independent security testing
Test in isolated, non-destructive environments:
1. Unauthorized API/database access and privilege escalation.
2. Agent prompt injection, tool bypass and malicious research artifacts.
3. Forged evidence, governance approval and certification revocation bypass.
4. Unsafe configuration, supply-chain and RPC response manipulation.
5. Unauthorized recovery, concurrent permission changes and BTES boundary violations.
6. Monitoring failure and fail-closed behavior.
7. Independently reproduce findings and preserve negative results.

## Phase 13 — PostgreSQL, API and security dashboard
Implement or extend versioned records for:
- Asset inventory, trust boundaries, threat models and control assessments.
- Workload identities, policies, grants, revocations and permission changes.
- Supply-chain provenance, dependency vulnerabilities and exception reviews.
- Agent/API/database/RPC security test evidence.
- Governance security events, incidents, corrective actions and audit trails.
- Independent assurance, certification status, expiration and revocation.

Dashboard should show security posture, identities/permissions, authorization failures, dependency findings, agent security, database/API controls, RPC integrity, governance safety, incidents, corrective actions, certification, evidence lineage and test coverage. Clearly distinguish detected findings, confirmed vulnerabilities, accepted risks and approved certifications.

## Phase 14 — Continuous assurance and certification
1. Define versioned baselines and control coverage.
2. Monitor configuration, permissions, dependencies and runtime changes.
3. Run independent security regression checks and produce evidence packages.
4. Bind certification to precise versions, scope and permissions.
5. Expire, restrict or revoke certification when required.
6. Require human governance for risk acceptance and certification approval.
7. Revalidate material changes; certification does not grant live-trading authority.

## Phase 15 — End-to-end safety certification
Verify:
1. Threat-model coverage and identity enforcement.
2. Least privilege and service isolation.
3. Secret handling, supply-chain integrity and agent prompt-injection resistance.
4. PostgreSQL/API authorization and RPC trust.
5. Research evidence integrity and BTRS authority.
6. BTPS accounting, governance approvals and certification revocation.
7. Incident containment and disaster-recovery security.
8. Independent assurance, fail-closed behavior and regression tests.
9. API/dashboard consistency and execution safety.

Use deterministic fixtures, independent reference calculations and controlled adversarial scenarios.

## Strict development requirements
- Preserve established architecture and reuse verified components.
- Do not fabricate security evidence or claim a passing scan proves security.
- Preserve point-in-time data integrity and independent validation.
- Do not weaken BTRS, governance, certification, revocation or paper accounting.
- No agent self-approval, unrestricted tools, automatic strategy activation or risk escalation.
- Do not permit recovery to revive revoked authority.
- No unauthorized production changes or destructive production testing.
- Never expose secrets in logs, reports or artifacts.
- **Keep `execution_enabled=false`; no private keys, signing, broadcasting or live-money trading.**
- **Phase 01 audit only until explicit user approval.**

## Phase 01 deliverables — required Cursor response
1. Existing functionality inventory.
2. Verified implementation status of previous missions.
3. Missing security controls and root causes.
4. Proposed zero-trust architecture.
5. Affected source files and PostgreSQL migrations.
6. Threat model and trust boundary inventory.
7. Workload identity and permission design.
8. Agent, API, database and RPC controls.
9. Governance and execution safety requirements.
10. Independent security testing and assurance plan.
11. Measurable acceptance criteria.
12. Recommended implementation sequence.

**STOP after Phase 01. Wait for explicit approval before making any changes.**

## Mission 28 acceptance checklist
- [ ] Assets and trust boundaries inventoried and threat-modeled.
- [ ] Default-deny, least-privilege identities and authorization verified.
- [ ] Agents cannot reach unauthorized tools or execution capabilities.
- [ ] Secrets and configuration protected and redacted.
- [ ] Dependencies and artifacts have verifiable integrity controls.
- [ ] PostgreSQL and API access authenticated and authorized.
- [ ] Blockchain RPC trust assumptions tested.
- [ ] BTRS and governance cannot be bypassed by alternate paths.
- [ ] Security monitoring detects material integrity/authorization failures.
- [ ] Independent adversarial tests demonstrate fail-closed behavior.
- [ ] Certification versioned, scoped, revocable and independently reviewed.
- [ ] `execution_enabled=false` throughout.

## Cursor starter instruction
Read `@Bittensor_Mission_28_Zero_Trust_Security_Cursor_Prompt.md` as the master specification. **Begin Phase 01 repository and security readiness audit only.** Inspect actual BTIS/BTAS/BTSS/BTBS/BTRS/BTPS/BTES code and verify prior missions' implementation. Report the 12 required deliverables and wait for explicit approval. Do not modify code, configuration, migrations or services. Keep `execution_enabled=false`; never sign or broadcast transactions.

## Preview of Mission 29
Quantitative Trading Platform Performance Engineering, Capacity Planning & Cost-Efficient Research Infrastructure.
