# Goal A — Bittensor TAO ↔ Alpha Critical Platform Recovery Mission

**Priority:** P0 — Restore research and paper trading, not live trading.

**Mandatory boundary:** `execution_enabled=false`. No private keys, signing, broadcasting, live orders, or real-money transactions.

## Objective

Restore the existing Bittensor quantitative research and paper-trading platform to a demonstrably functional, current, independently validated state. Preserve the existing architecture and development principles. Do not assume that previously specified missions were implemented.

## Reported symptoms to verify

- Finney runtime spec 494 causes the blockchain collector to disconnect.
- Stored chain data covers approximately 55 hours and ends on November 21, 2026.
- A reported 5,301-block gap exists.
- All 1,536 stored signals are `UNVALIDATED` and originate from a single block.
- The paper-trading pass returned 1,536 refusals and zero fills.
- No approved risk policy or `VALIDATED` strategy is available.
- Live execution is hard-disabled.

These are reported observations, not independently verified root causes.

## Recovery workstreams and priorities

| Priority | Workstream | Required outcome |
|---|---|---|
| P0 | Collector compatibility | Decode required Finney spec 494 data and resume ingestion |
| P0 | Historical backfill | Investigate and recover the reported 5,301-block gap where archival data exists |
| P1 | Data integrity | Verify finalized, continuous, current blockchain observations |
| P1 | Analytics and signals | Rebuild point-in-time-correct features and signals |
| P1 | Strategy validation | Independently validate eligible strategies under approved criteria |
| P1 | Risk governance | Establish explicitly approved BTRS paper-trading policy |
| P2 | Paper execution | Demonstrate authorized virtual fills and correct accounting |
| P2 | End-to-end acceptance | Prove deterministic replay, reconciliation, and sustained operation |

## Architecture and intended data flow

Finney blockchain → BTIS collector → BTAS analytics → BTSS signals → BTBS strategy validation → BTRS risk authority → BTPS virtual paper trading → portfolio reconciliation.

BTES remains unsigned readiness only; execution remains disabled.

---

# Cursor Agent Master Prompt

## Role

Act as a principal Bittensor/Substrate runtime engineer, Python distributed-systems engineer, PostgreSQL data-integrity engineer, quantitative research validation engineer, risk governance architect, and paper-trading reconciliation specialist.

## Primary objective

Diagnose and restore the existing Bittensor TAO ↔ Alpha research and paper-trading platform. Address Finney runtime spec 494 compatibility, historical ingestion continuity, analytics and signal generation, strategy validation, BTRS risk-policy readiness, and BTPS paper-trading functionality without enabling live execution.

## Phase 01 — Repository and root-cause audit ONLY

**Do not modify source code, database records, configuration, or dependencies. Wait for explicit user approval after the audit.**

### A. Blockchain ingestion

1. Identify active Finney RPC endpoints and transport mechanisms.
2. Inspect runtime version and metadata detection.
3. Locate exactly where spec 494 decoding fails.
4. Determine whether failure is in metadata decoding, type registry resolution, storage decoding, RPC handling, or application parsing.
5. Inspect Substrate/Polkadot client dependencies and versions.
6. Identify existing compatible decoders or metadata-handling approaches.
7. Inspect reconnection, retry, and timeout behavior.
8. Inspect chain cursor and finalized-head tracking.
9. Determine whether unsupported current blocks prevent ingestion of older supported blocks.
10. Identify safe compatibility fixtures and reproduction procedures.

### B. Historical data integrity

1. Verify latest stored block and timestamp.
2. Recalculate missing block ranges.
3. Inspect historical backfill scheduling.
4. Inspect gap detection and repair.
5. Verify finalized block hashes and parent relationships.
6. Inspect reorganization handling.
7. Verify database uniqueness and idempotency constraints.
8. Inspect historical runtime-version boundaries.
9. Determine whether supported historical blocks can be recovered independently of spec 494.
10. Document archival RPC availability limitations.

### C. Analytics and signals

1. Inspect BTAS feature generation.
2. Inspect BTSS signal generation.
3. Identify why 1,536 signals reference one block.
4. Verify timestamps and point-in-time availability.
5. Inspect signal lifecycle states.
6. Inspect validation criteria.
7. Inspect strategy/signal relationships.
8. Identify stale or invalid research evidence.
9. Inspect historical replay and signal regeneration.
10. Plan safe reprocessing without destroying prior evidence.

### D. Strategy validation and BTRS

1. Inspect BTBS strategy validation.
2. Identify strategies genuinely eligible for validation.
3. Inspect statistical and execution-aware testing.
4. Inspect independent certification and approval.
5. Inspect BTRS policy configuration.
6. Determine why no usable risk policy exists.
7. Trace risk decisions behind paper refusals.
8. Verify conservative default-deny behavior.
9. Identify missing approval and policy dependencies.
10. Do not propose permissive policies merely to force fills.

### E. Paper trading and accounting

1. Trace 1,536 reported refusals to their reasons.
2. Inspect BTPS virtual fill simulation.
3. Inspect TAO/Alpha balances and fees.
4. Inspect slippage and liquidity assumptions.
5. Inspect idempotency and concurrency safeguards.
6. Inspect portfolio reconciliation.
7. Inspect audit evidence.
8. Inspect execution-disabled enforcement.
9. Identify deterministic fixtures where authorized paper fills are legitimate.
10. Preserve existing paper-ledger history.

### Phase 01 deliverables

1. Verified repository architecture.
2. Exact failure reproduction instructions.
3. Root-cause findings with file and line references.
4. Runtime spec 494 compatibility assessment.
5. Historical gap and backfill assessment.
6. Data integrity findings.
7. Signal generation and validation findings.
8. Strategy validation findings.
9. BTRS risk policy and refusal analysis.
10. BTPS accounting assessment.
11. Affected files, database migrations, and dependencies.
12. Proposed phased recovery architecture.
13. Regression and integration test plan.
14. Measurable acceptance criteria.
15. Risks and recommended implementation order.

**STOP after Phase 01 and await explicit approval.**

## Phase 02 — Runtime compatibility repair

After approval, implement verified Finney runtime metadata and storage-type compatibility; preserve decoding across historical runtime versions; add regression fixtures for spec 494 and previously supported specs; restore safe reconnection and cursor behavior; fail visibly on unsupported data; never silently skip blocks.

## Phase 03 — Historical backfill recovery

Recover supported missing blocks; verify canonical identity, finality, timestamps, and parent hashes; preserve idempotent writes; explicitly track unavailable ranges; never fabricate chain data or advance continuity checkpoints over gaps.

## Phase 04 — Data integrity certification

Validate completeness and continuity, reconcile independent chain observations where feasible, certify provenance, detect stale or inconsistent records, and invalidate downstream evidence after corrections.

## Phase 05 — Analytics pipeline recovery

Restore deterministic BTAS features, enforce historical availability, validate TAO/Alpha market-state calculations, test freshness and consistency, and preserve feature lineage.

## Phase 06 — Signal pipeline recovery

Investigate single-block signal concentration, regenerate signals from certified history, validate timestamps and inputs, preserve old evidence, and distinguish generated, eligible, rejected, and validated states.

## Phase 07 — Strategy validation readiness

Restore reproducible BTBS validation, require out-of-sample and appropriate robustness tests, validate execution assumptions, prevent self-certification, and establish eligibility only through approved criteria.

## Phase 08 — BTRS policy readiness

Propose explicit paper-trading risk policies; require authorized human approval before activation; preserve default-deny; enforce exposure, concentration, freshness, and eligibility; test both refusal and authorization paths.

## Phase 09 — Paper-trading recovery

Restore risk-authorized virtual paper execution; validate TAO/Alpha swaps, fees, slippage, balances, positions, idempotency, and immutable accounting evidence. Do not manufacture fills.

## Phase 10 — End-to-end integration validation

Run certified data through analytics, signals, validation, risk, and paper trading; verify deterministic outputs, legitimately authorized virtual fills, correct refusals, reconciled balances, and absence of live transaction calls.

## Phase 11 — Reliability and monitoring

Monitor finalized-head lag, collector errors and reconnection, gaps and backfill progress, signal freshness, strategy validation, risk-policy availability, paper refusals/fills, and certification invalidation.

## Phase 12 — Independent recovery acceptance

Reproduce original failures, verify fixes, demonstrate ingestion over an agreed observation period, verify historical continuity or explicitly document unavailable ranges, confirm research correctness and genuine approvals, demonstrate authorized virtual fills with correct accounting, and verify all governance and safety boundaries.

## Non-negotiable constraints

- `execution_enabled=false` at all times.
- No private keys, signing, broadcasting, live orders, or real-money transactions.
- No BTRS bypass or fabricated risk approval.
- No automatic strategy certification or self-approval.
- No artificial paper fills to satisfy acceptance tests.
- No silent historical data mutation, missing-block skips, or point-in-time leakage.
- No destructive production tests.
- No code, database, configuration, or dependency changes before explicit approval after Phase 01.

## Definition of recovery success

1. Collector handles required Finney runtime versions.
2. Historical continuity is verified or unavailable ranges documented.
3. Current finalized blockchain data is reliably ingested.
4. Analytics and signals use correct time-aligned data.
5. At least one strategy is independently validated under approved criteria.
6. An explicitly approved BTRS paper risk policy is active.
7. Legitimately authorized virtual paper fills are demonstrated without bypassing controls.
8. Virtual TAO/Alpha balances, fees, and positions reconcile.
9. Monitoring detects ingestion, validation, and accounting failures.
10. Execution remains disabled, with signing and broadcasting inaccessible.

## Initial Cursor instruction

Perform **Phase 01 only**. Inspect the actual repository, reproduce the reported failures, and provide a detailed root-cause audit and recovery proposal with exact file references and acceptance tests. **Wait for explicit approval before changing anything.**
