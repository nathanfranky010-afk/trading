# Goal A — BTAS Transaction Recovery, BTSS Synchronization and BTIS Continuity

## Recovery status and bottleneck analysis

The platform has three separate recovery bottlenecks: BTIS historical backfill is stopped and spec 494 ingestion is unavailable; BTAS is processing its first uncommitted transaction; BTSS is waiting for committed upstream analytics. The strategy process is not necessarily defective.

| Metric | Reported value |
|---|---|
| Database | btis_test |
| First stored block | 9,541,914 |
| Stored head | 9,558,473 |
| Expected inclusive range | 16,560 blocks |
| Stored blocks | 11,763 |
| Missing blocks | 4,797 |
| Coverage within stored range | 71.03% |
| Missing coverage | 28.97% |
| Missing range | 9,544,554–9,549,350 |
| Original gap | 5,301 |
| Recovered | 504 (9.51%) |
| Job | 109, paused |
| Cursor | 9,544,554 |
| Historical worker | Stopped |
| Last error | Archive load-shed on state_call |
| Historical runtime | Spec 492 |
| Spec 494 blocks stored | None |
| Analytics checkpoint | 9,555,569 |
| Strategy watermark | 9,555,569 |
| Analytics lag | 2,904 blocks |
| Signals | 1,536, all UNVALIDATED |
| Strategy follow interval | 300 seconds |

Coverage refers to the stored height range, not the current finalized chain head. Job 109 may not resume automatically because its worker is stopped.

## Architecture and priorities

BTIS → BTAS → BTSS → BTBS → BTRS → BTPS.

BTAS is processing pool rows inside one open transaction. Potential risks include delayed visibility, rollback cost, MVCC retention, checkpoint stagnation, repeated processing and limited progress visibility. This is not proof of a defect. Determine whether the worker is progressing, blocked or stalled before intervention.

Evaluate bounded restart-safe batches, with analytics outputs and corresponding checkpoints committed atomically. Advance the strategy-ready watermark only when all required analytics dependencies are complete. Determine batch size from measurements.

| Priority | Task |
|---|---|
| P0 | Diagnose active BTAS transaction |
| P0 | Restore spec 494 compatibility |
| P0 | Establish safe Job 109 resumption |
| P1 | Evaluate bounded analytics transactions |
| P1 | Verify strategy synchronization |
| P1 | Recover and certify historical continuity |
| P2 | Establish genuine strategy validation |
| P2 | Establish approved BTRS policy |
| P2 | Demonstrate authorized paper trading |

# Cursor Agent — Master Prompt

## Objective

Restore reliable, incremental analytics processing, downstream strategy synchronization, historical backfill, and current blockchain ingestion. Preserve the established architecture and development principles.

Use the reported state above as the baseline, not as independently verified findings. Analytics follow is in test mode, its first pass has not committed, and candle, flow and whale checkpoints have not advanced. Strategies completed one pass and are waiting for their next 300-second interval.

## Phase 01 — Read-only repository and runtime audit

Do not modify source code, configuration, dependencies, database records, or running processes.

### Workstream A — BTAS transaction diagnostics

1. Identify the active analytics process and database session.
2. Inspect transaction age using PostgreSQL activity statistics.
3. Inspect active queries and wait events.
4. Determine whether the session is actively processing, waiting on locks, or idle in transaction.
5. Inspect blocking sessions.
6. Inspect application logs and measurable processing progress.
7. Inspect transaction boundaries in the analytics implementation.
8. Identify why the entire first pass uses one transaction.
9. Inspect pool-row selection and query execution plans using safe diagnostic methods.
10. Inspect relevant indexes and query performance.
11. Determine whether repeated historical scans occur.
12. Inspect candle, flow, and whale computation dependencies.
13. Inspect checkpoint persistence.
14. Determine whether checkpoint updates are atomic with analytics outputs.
15. Estimate rollback and restart consequences.
16. Identify memory, CPU, database, and transaction retention risks.
17. Propose bounded transaction processing where appropriate.
18. Propose durable batch-level progress reporting.
19. Identify affected files and migration requirements.
20. Produce verified root-cause findings.

Do not terminate the active analytics transaction without explicit authorization.

### Workstream B — BTSS strategy synchronization

1. Inspect the strategy follow process.
2. Verify the configured 300-second interval.
3. Inspect the strategy watermark calculation.
4. Verify candle, flow, and whale checkpoint dependencies.
5. Determine whether the strategy worker correctly waits for committed analytics.
6. Inspect signal generation ranges.
7. Investigate why existing signals originate from a single block.
8. Verify signal idempotency.
9. Verify strategy lifecycle states.
10. Verify UNVALIDATED signal handling.
11. Inspect historical gap awareness.
12. Inspect stale analytics rejection.
13. Verify point-in-time correctness.
14. Propose safe incremental strategy catch-up.
15. Define acceptance tests for downstream advancement.

Do not bypass analytics dependencies or force signal validation.

### Workstream C — Job 109 historical recovery

1. Verify persisted job status and cursor.
2. Verify the remaining gap boundaries.
3. Confirm that the historical worker is stopped.
4. Determine why the worker stopped instead of remaining in a scheduled retry state.
5. Inspect the exact archive load-shed response.
6. Inspect state_call request frequency and cost.
7. Inspect historical runtime metadata retrieval.
8. Inspect redundant archive requests.
9. Inspect retry, backoff, and circuit-breaker behavior.
10. Determine safe job resumption requirements.
11. Investigate authorized alternative archive providers.
12. Verify cursor durability.
13. Verify idempotent block storage.
14. Verify gap reconciliation.
15. Propose a sustainable archive request-budget strategy.

Do not reset Job 109 or delete recovered blocks.

### Workstream D — Finney spec 494 compatibility

1. Reproduce the exact spec 494 failure in isolation.
2. Identify the failing decoder, RPC method, metadata type, or storage item.
3. Inspect Substrate client dependency compatibility.
4. Compare runtime metadata across relevant versions.
5. Inspect runtime-specific metadata caching.
6. Verify historical runtime selection.
7. Prepare spec 492 and spec 494 regression fixtures.
8. Inspect current finalized-head collection.
9. Propose independent current and historical ingestion workers.
10. Define compatibility and continuity acceptance criteria.

## Phase 01 deliverables

1. Verified runtime and repository status.
2. Analytics transaction age and activity findings.
3. PostgreSQL wait-event and lock analysis.
4. Analytics progress assessment.
5. Root cause of delayed checkpoint visibility.
6. Query performance and indexing findings.
7. Proposed bounded transaction architecture.
8. Atomic output and checkpoint persistence design.
9. Strategy watermark dependency analysis.
10. Strategy catch-up and idempotency design.
11. Job 109 stoppage root cause.
12. Archive request-budget and retry design.
13. Spec 494 compatibility assessment.
14. Historical and current ingestion isolation design.
15. Affected source files and migrations.
16. Regression and integration test plan.
17. Measurable recovery acceptance criteria.
18. Recommended implementation sequence.

**STOP after Phase 01. Wait for explicit user approval before implementing any changes.**

## Phase 02 — Analytics transaction and checkpoint remediation

After approval:

- Implement bounded processing batches where justified.
- Commit analytics outputs and corresponding checkpoints atomically.
- Preserve deterministic calculations.
- Prevent partial batches from becoming strategy-eligible.
- Implement durable progress reporting.
- Preserve restart-safe processing.
- Verify idempotent analytics persistence.
- Test interruption and recovery.
- Measure batch performance.
- Prevent checkpoint advancement over uncertified data.

## Phase 03 — Strategy synchronization recovery

- Consume committed analytics outputs only.
- Derive the strategy-ready watermark from required analytics dependencies.
- Process eligible ranges incrementally.
- Preserve point-in-time correctness.
- Respect historical gap boundaries and feature lookback requirements.
- Prevent duplicate signals.
- Preserve existing signal evidence.
- Maintain strategy validation and risk governance.

## Phase 04 — Historical backfill resumption

- Resume Job 109 only after authorization.
- Preserve the verified cursor.
- Respect archive provider limits.
- Implement bounded retry behavior.
- Preserve recovered blocks.
- Verify canonical block identity.
- Track unresolved historical ranges.
- Verify historical continuity after recovery.

## Phase 05 — Spec 494 and current ingestion recovery

- Implement verified runtime compatibility.
- Preserve supported historical decoding.
- Add runtime-specific regression tests.
- Restore current finalized-block collection.
- Keep historical and current ingestion checkpoints independent.
- Never silently skip unsupported blocks.

## Phase 06 — Independent integration acceptance

Verify:

- Analytics transactions commit successfully.
- Analytics checkpoints advance durably.
- Interrupted batches recover without duplicate effects.
- Strategy watermarks advance only after required analytics are committed.
- Historical gaps are respected by feature and strategy calculations.
- Job 109 resumes safely.
- Historical continuity is verified.
- Spec 494 blocks are collected and decoded correctly.
- Current and historical ingestion operate independently.
- Existing governance and safety controls remain enforced.

## Mandatory restrictions

- Keep `execution_enabled=false`.
- No private keys, signing, broadcasting, or live trading.
- Do not terminate running processes without authorization.
- Do not reset checkpoints or delete historical records.
- Do not bypass archive provider rate limits.
- Do not fabricate missing blockchain data.
- Do not force strategy validation.
- Do not bypass BTRS.
- Do not expose incomplete analytics as certified.
- Do not advance continuity checkpoints over missing data.
- Do not introduce point-in-time leakage.
- Do not modify anything before Phase 01 approval.

## Initial instruction

Execute Phase 01 only. Prioritize determining whether the active analytics transaction is making measurable progress, waiting on a database dependency, or stalled. Investigate BTSS synchronization, Job 109 recovery, and spec 494 compatibility independently. Provide verified findings, source references, proposed changes, and acceptance criteria. Wait for my explicit approval before implementation.

# Recovery acceptance checklist

- [ ] Determine the actual state of the active analytics transaction.
- [ ] Verify successful analytics commit and checkpoint advancement.
- [ ] Establish bounded, restart-safe analytics processing where necessary.
- [ ] Verify BTSS advances beyond watermark 9,555,569.
- [ ] Verify signal generation across eligible historical ranges.
- [ ] Resume Job 109 safely from cursor 9,544,554.
- [ ] Recover and verify the remaining 4,797 historical blocks.
- [ ] Successfully collect and decode spec 494 blocks.
- [ ] Verify independent current and historical ingestion.
- [ ] Preserve all risk governance and execution-disabled controls.

## Immediate recommendation

Do not restart the entire platform. First investigate the active BTAS transaction using read-only PostgreSQL diagnostics. If it is progressing normally, allow it to finish. If it is stalled, identify the precise cause before authorizing intervention. Continue investigating spec 494 compatibility and Job 109 recovery independently.

Goal A remains incomplete. The immediate engineering objective is reliable blockchain ingestion and durable analytics checkpoint advancement, not generating more unvalidated signals or forcing paper-trading fills.
