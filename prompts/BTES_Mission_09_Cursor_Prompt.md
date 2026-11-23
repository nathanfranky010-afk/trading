# MISSION 09 — BTES Trading Execution System Readiness and Safety Architecture

## Role
Act as a senior quantitative trading systems architect, Bittensor blockchain engineer, Python and TypeScript software architect, PostgreSQL engineer, and trading infrastructure security specialist.

## Primary objective
Design and integrate the Bittensor Trading Execution System (BTES) into the existing TAO ↔ Alpha trading platform.

This mission is limited to execution architecture, validation, security, dry-run transaction construction, operational readiness, and testing. **Real-money execution must remain disabled.**

## Target architecture
BTIS (verified blockchain state) → BTAS (analytics) → BTSS (strategy signals) → BTRS (risk approvals) → BTPS (paper-trading evidence) → BTES (dry-run execution readiness).

BTBS provides historical simulation evidence to inform validation. Signing and broadcasting are prohibited throughout this mission.

## Phase 01 — Complete system audit
Before writing code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, and BTPS implementations.
2. Review established architecture and development principles.
3. Verify operational readiness of every upstream component.
4. Inspect existing execution-related code and configuration.
5. Identify wallet, key-management, signing, and broadcasting interfaces, if any.
6. Inspect the BTRS risk approval contract.
7. Inspect BTPS simulated orders and fills.
8. Review PostgreSQL schemas, migrations, and workers.
9. Review Bittensor runtime compatibility handling.
10. Identify security weaknesses, integration gaps, and missing safety controls.

Produce a detailed audit before proposing implementation changes. Do not assume prior missions have been implemented simply because their specifications exist.

## Phase 02 — Execution architecture and policy design
**Only after explicit approval:**

1. Define execution intent and order schemas.
2. Implement a versioned execution policy.
3. Require valid upstream data checkpoints.
4. Require current BTRS approval.
5. Require explicit runtime compatibility.
6. Validate subnet identity and transaction parameters.
7. Enforce size, liquidity, and price-impact constraints.
8. Enforce expiration deadlines.
9. Define deterministic idempotency keys.
10. Fail closed when required information is unavailable.

## Phase 03 — Unsigned transaction preparation
Implement a dry-run transaction builder that:

1. Supports planned TAO → Alpha and Alpha → TAO swap intents.
2. Constructs unsigned transaction representations.
3. Validates supported runtime call structures.
4. Estimates fees where reliable data is available.
5. Checks expected balance requirements.
6. Validates slippage constraints.
7. Detects stale transaction assumptions.
8. Produces auditable validation artifacts.
9. Never accesses private signing keys.
10. Never broadcasts transactions.

Use official, version-compatible Bittensor interfaces when possible. Document unsupported runtime versions and assumptions.

## Phase 04 — Order lifecycle and recovery
Define a strict dry-run state machine with states such as:

- `CREATED`
- `VALIDATING`
- `VALIDATED`
- `REJECTED`
- `EXPIRED`
- `DRY_RUN_COMPLETE`
- `CANCELLED`
- `FAILED`

Implement valid transitions, immutable audit events, idempotent processing, transactional state updates, restart recovery, retry classification, deadlines, partial-failure handling, emergency halts, and concurrency tests. Do not introduce active live submission paths.

## Phase 05 — Security architecture

1. Keep `execution_enabled=false`.
2. Prohibit signing and broadcasting.
3. Do not request or store wallet seed phrases or private keys.
4. Separate dry-run logic from signing-capable dependencies.
5. Enforce least-privilege service permissions.
6. Prevent secrets from entering logs.
7. Reject unsafe configuration changes.
8. Document trust boundaries and threat model.
9. Test fail-closed behavior.
10. Require a separate, explicitly approved future mission for any live-execution activation.

## Phase 06 — PostgreSQL and observability
Design or extend persistence for:

- Execution intents and order state transitions
- Dry-run validation records
- Risk decision references and execution policy versions
- Fee estimates and runtime compatibility records
- Failure classifications and operational alerts
- Audit logs and worker checkpoints

Preserve deterministic identifiers, database integrity, and full numerical precision.

## Phase 07 — Execution readiness dashboard
Display:

- Execution system status and **dry-run-only mode**
- Runtime compatibility and upstream readiness
- Risk approval validity
- Unsigned transaction validation
- Pending, expired, and rejected intents
- Fee estimates and expiration warnings
- Emergency halt status
- Worker health and audit history

Never present simulated or dry-run transactions as real blockchain executions.

## Phase 08 — Comprehensive testing
Test:

1. Missing upstream checkpoints
2. Unsupported runtime versions
3. Expired risk approvals
4. Insufficient balances
5. Invalid subnet identifiers
6. Duplicate execution intents
7. Stale blockchain state
8. Invalid transaction parameters
9. Illegal order state transitions
10. Concurrent worker processing
11. Restart recovery
12. Emergency halt enforcement
13. Database integrity
14. Logging and credential protection
15. API and dashboard integration
16. Existing regression tests

Include negative tests proving no dry-run code path can sign or broadcast transactions.

## Strict development requirements

- Preserve the existing architecture and reuse validated components.
- Do not fabricate blockchain state or bypass BTIS/BTRS readiness checks.
- Do not weaken runtime compatibility enforcement.
- Do not modify production databases or activate production services without approval.
- Do not request private keys, implement active signing, or broadcast transactions.
- Keep `execution_enabled=false`.
- Do not weaken tests to force success.
- Wait for approval between phases.

## Measurable acceptance criteria

1. Every upstream component is checked for readiness with recorded evidence.
2. Every execution intent requires valid BTRS authorization.
3. Unsupported runtimes and stale state are rejected deterministically.
4. Unsigned payloads validate without access to private keys.
5. Duplicate intents cannot create duplicate state transitions.
6. Order transitions are fully auditable and restart-safe.
7. Emergency halt prevents further dry-run processing.
8. Dashboard explicitly identifies all activity as dry-run-only.
9. Automated negative tests demonstrate signing and broadcasting are unreachable.
10. `execution_enabled=false` is enforced in configuration and tests.
11. Relevant existing regression tests pass without weakening assertions.

## Initial Cursor instruction — Phase 01 only

Begin with **Phase 01 — Complete System Audit**. Provide:

1. Current BTES functionality inventory.
2. Complete upstream readiness assessment.
3. Root causes of missing or unsafe functionality.
4. Proposed architecture.
5. Affected source files and migrations.
6. Mathematical validation methods, including fees, slippage, precision, and balance constraints.
7. Security threat model.
8. Measurable acceptance criteria.
9. Implementation roadmap.
10. Testing and rollback plan.

**Do not modify code until I approve the proposed implementation.**

## Following mission
Mission 10 — End-to-End Integration, Reliability, and Production Readiness Validation, still without authorizing live trading.
