# MISSION 15 — Strategy Governance, Experiment Reproducibility and Paper-Trading Promotion Gates

## Role

Act as a principal quantitative trading systems architect, Bittensor blockchain engineer, Python engineer, PostgreSQL database architect, security engineer, and model governance specialist.

## Primary objective

Design and integrate a formal strategy governance, research reproducibility, and paper-trading promotion framework into the existing Bittensor TAO ↔ Alpha trading platform.

The system must prevent unapproved strategies from entering paper trading, preserve immutable evidence supporting each decision, and enforce strategy lifecycle policies consistently across workers, APIs, databases, and dashboards.

**This mission does not authorize live trading.**

## Phase 01 — Repository and governance readiness audit

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Read established architecture and development principles.
3. Inspect Missions 12–14 artifacts and implementation status.
4. Verify the existing strategy registry and configuration system.
5. Inspect research experiment storage and provenance.
6. Verify out-of-sample and robustness evidence.
7. Inspect BTRS authorization and risk enforcement.
8. Inspect BTPS activation and lifecycle behavior.
9. Review existing database migrations, APIs and dashboards.
10. Identify missing governance controls and bypass paths.
11. Review identity, authorization and audit mechanisms.
12. Produce a detailed gap analysis and proposed architecture.

Do not assume previous missions are complete without evidence.

## Phase 02 — Immutable strategy registry

After explicit approval:

1. Define stable strategy identifiers.
2. Define immutable strategy version identifiers.
3. Record code revision references.
4. Record parameter configuration hashes.
5. Record feature dependencies.
6. Record subnet eligibility constraints.
7. Record execution assumptions.
8. Record risk policy dependencies.
9. Record creation timestamps and ownership.
10. Reject silent modification of approved versions.

Any material change must create a new version requiring fresh validation.

## Phase 03 — Research experiment reproducibility

Implement:

1. Dataset provenance references.
2. Dataset versions and checksums.
3. Source block and timestamp coverage.
4. Strategy code revision references.
5. Parameter and configuration snapshots.
6. Dependency and environment metadata.
7. Deterministic random seeds where applicable.
8. Backtest engine version references.
9. Fee and liquidity model versions.
10. Reproduction verification records.

Distinguish exact deterministic reproduction from statistically consistent reruns when exact equality is not appropriate.

## Phase 04 — Evidence validation

Validate:

- Historical data completeness
- Feature timestamp correctness
- No unresolved look-ahead leakage
- Out-of-sample evaluation
- Walk-forward results
- Robustness testing
- Statistical uncertainty
- Transaction cost assumptions
- Liquidity feasibility
- BTRS risk compliance

Missing, stale, incompatible or unverifiable evidence must block promotion.

## Phase 05 — Promotion eligibility engine

Implement a versioned, deterministic eligibility policy.

Each decision must include:

1. Strategy version.
2. Required evidence references.
3. Policy version.
4. Individual gate outcomes.
5. Rejection or blocking reasons.
6. Evaluation timestamp.
7. Data freshness.
8. Runtime compatibility.
9. Overall eligibility decision.
10. Reproducible decision identifier.

**Eligibility is not approval.** Do not allow a passing eligibility check to activate a strategy automatically.

## Phase 06 — Approval workflow

Implement:

1. Explicit approval requests.
2. Authorized approver identity.
3. Role-based access controls.
4. Separation of eligibility and approval.
5. Approval scope and expiration.
6. Approval rejection and revocation.
7. Immutable approval history.
8. Idempotent decision processing.
9. Prevention of self-approval if required by policy.
10. Verification before every activation.

Do not invent or hardcode a real approver identity.

## Phase 07 — Strategy lifecycle governance

Define states such as:

- DRAFT
- RESEARCH_VALIDATED
- PENDING_APPROVAL
- PAPER_APPROVED
- PAPER_ACTIVE
- WATCH
- REDUCED
- SUSPENDED
- RETIRED

Specify allowed transitions and authorization requirements.

Requirements:

1. No transition without policy validation.
2. No activation without current approval.
3. No automatic reactivation from suspension.
4. No reuse of revoked approvals.
5. No approval inheritance across changed versions.
6. No bypass through direct worker invocation.
7. No bypass through API calls.
8. No bypass through database inconsistencies.
9. Deterministic recovery after restarts.
10. Complete transition audit history.

## Phase 08 — Policy enforcement and approval invalidation

Invalidate or suspend approval eligibility when:

1. Strategy code changes materially.
2. Strategy parameters change.
3. Research evidence is invalidated.
4. Required data becomes unverifiable.
5. Runtime assumptions become incompatible.
6. Required risk policies change incompatibly.
7. Approval expires or is revoked.
8. Strategy is suspended by BTRS.
9. Governance configuration becomes invalid.
10. Critical integrity checks fail.

Enforcement must fail closed. Do not silently restore approvals after recovery.

## Phase 09 — PostgreSQL and governance dashboard

Implement or extend:

- Strategy registry
- Immutable strategy versions
- Experiment provenance records
- Reproducibility verification results
- Evidence validation results
- Promotion eligibility evaluations
- Approval requests
- Approval decisions
- Lifecycle transition records
- Approval invalidation records
- Governance audit history

Dashboard requirements:

- Strategy registry
- Strategy version details
- Research evidence links
- Reproducibility status
- Promotion gate outcomes
- Pending approval requests
- Authorized approval history
- Strategy lifecycle status
- Suspension and retirement reasons
- Governance readiness indicators

Do not display unsupported approval or validation claims.

## Phase 10 — Integration, security and testing

Test:

1. Immutable strategy version enforcement.
2. Dataset and configuration provenance.
3. Reproducibility verification.
4. Missing evidence rejection.
5. Invalid out-of-sample evidence rejection.
6. Expired approval rejection.
7. Unauthorized approval rejection.
8. Approval revocation.
9. Material change invalidation.
10. Suspended strategy activation rejection.
11. Direct worker bypass prevention.
12. API authorization.
13. Concurrent approval and activation races.
14. Database consistency and transaction boundaries.
15. Restart recovery.
16. Audit log integrity.
17. Dashboard correctness.
18. Existing regression tests.

Define measurable acceptance criteria for each phase.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated components.
- Do not fabricate research evidence or trading results.
- Do not bypass runtime compatibility checks.
- Do not use future information.
- Do not weaken BTRS controls.
- Do not bypass authorization or approval requirements.
- Do not automatically promote strategies.
- Do not automatically reactivate suspended strategies.
- Do not modify production databases without approval.
- Do not activate production services without approval.
- Keep `execution_enabled=false`.
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation.

## Initial Cursor instruction

**Begin with Phase 01 only.**

Inspect the actual repository and verify existing strategy governance, research reproducibility, approval, and paper-trading activation mechanisms.

Provide:

1. Current functionality inventory.
2. Missing governance capabilities and root causes.
3. Proposed architecture.
4. Affected files and database migrations.
5. Strategy registry and provenance design.
6. Approval and authorization model.
7. Promotion eligibility policy.
8. Lifecycle and invalidation rules.
9. Measurable acceptance criteria.
10. Testing strategy and implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Mission 15 acceptance criteria

- [ ] Strategy versions are immutable and traceable.
- [ ] Research experiments preserve sufficient reproduction metadata.
- [ ] Promotion eligibility is separate from approval.
- [ ] Missing or invalid evidence blocks promotion.
- [ ] Only authorized approval decisions are accepted.
- [ ] Material changes invalidate prior approval eligibility.
- [ ] Suspended strategies cannot reactivate automatically.
- [ ] Workers and APIs cannot bypass governance gates.
- [ ] Concurrent operations cannot produce unauthorized activation.
- [ ] Governance history and decisions are auditable.
- [ ] `execution_enabled` remains `false`.

## Next mission

**Mission 16 — End-to-End Paper-Trading Certification, Operational Resilience & Release Readiness.**
