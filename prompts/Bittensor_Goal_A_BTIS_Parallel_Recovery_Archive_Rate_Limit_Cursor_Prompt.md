# Goal A — BTIS Parallel Recovery and Archive Rate-Limit Remediation

## Recovery status assessment

BTIS has two distinct ingestion blockers: historical spec 492 ingestion is constrained by archive rate limits, while current ingestion is blocked by spec 494 compatibility. Resolving the historical gap alone will not restore current collection.

## Reported recovery snapshot

| Metric | Value |
|---|---:|
| Database | btis_test |
| Active backfill job | 109 |
| Original missing blocks | 5,301 |
| Recovered blocks | 504 (9.51%) |
| Remaining blocks | 4,797 |
| Original gap start | 9,544,050 |
| Last recovered block | 9,544,553 |
| Job cursor / remaining gap start | 9,544,554 |
| Remaining gap end (inclusive) | 9,549,350 |
| Stored head | 9,558,473 |
| Historical runtime | spec 492 |
| Current runtime | spec 494 |
| Archive historical-work budget | Exhausted; waiting to retry |
| Current collection | Not operational |

These are reported observations, not independently verified repository results. Stored head is not proof of contiguous coverage.

## Engineering priorities

| Priority | Task | Status |
|---|---|---|
| P0 | Finney spec 494 decoder compatibility | Unresolved |
| P0 | Archive RPC rate-limit handling | Degraded |
| P0 | Independent historical and current ingestion | Requires verification |
| P1 | Complete historical gap recovery | In progress |
| P1 | Blockchain data integrity certification | Blocked |
| P2 | Analytics and signal regeneration | Blocked |
| P2 | Strategy validation | Blocked |
| P2 | Risk policy activation | Blocked |
| P2 | Paper-trading restoration | Blocked |

Do not wait for Job 109 to finish before investigating spec 494. Proceed with independent workstreams and appropriate resource isolation.

## Archive ingestion improvements to investigate

- Persistent backfill checkpoints and restart-safe cursors.
- Rate-limit-aware exponential backoff with jitter.
- Configurable historical request budgets.
- Authorized alternative archive providers with independent quotas.
- Separate historical and current ingestion workers.
- Circuit breakers and provider health monitoring.
- Runtime metadata caching keyed to the correct runtime identity.
- Idempotent block storage and gap reconciliation.

Repeated reconnection may not replenish a provider's historical-work budget. Respect provider limits and retry guidance.

## Estimated remaining duration

These estimates assume sustained successful block ingestion, including retry delays; they are not forecasts of actual provider throughput.

| Effective blocks/minute | Approximate remaining duration |
|---:|---|
| 1 | 79h 57m |
| 5 | 15h 59m |
| 10 | 8h |
| 30 | 2h 40m |
| 60 | 1h 20m |

---

# Cursor Agent Master Prompt

## Current reported state

- Database: btis_test
- Active backfill job: 109
- Original gap: 5,301 blocks
- Recovered blocks: 504
- Remaining gap: 4,797 blocks
- Current cursor: 9,544,554
- Remaining gap range: 9,544,554–9,549,350 inclusive
- Historical runtime: spec 492
- Stored head: 9,558,473
- Archive historical-work budget: exhausted
- Current Finney spec 494 ingestion: unavailable

## Objective

Restore historical and current blockchain ingestion as independent recovery workstreams.

Do not allow historical archive rate limits to unnecessarily block current finalized-block ingestion.

## Workstream A — Historical backfill

1. Inspect Job 109 without interrupting its operation.
2. Verify persisted checkpoints and cursor semantics.
3. Verify the remaining historical gap.
4. Identify the exact archive rate-limit response.
5. Determine whether reconnecting contributes to repeated throttling.
6. Inspect retry delays, backoff, and provider budget handling.
7. Investigate authorized alternative archive providers.
8. Evaluate historical metadata caching and redundant RPC calls.
9. Verify idempotent block persistence.
10. Propose a sustainable historical backfill strategy.

## Workstream B — Spec 494 compatibility

1. Reproduce the exact spec 494 decoding failure in isolation.
2. Identify the failing RPC method, metadata type, storage item, or application decoder.
3. Compare spec 492 and spec 494 runtime metadata.
4. Inspect installed Substrate client dependencies.
5. Determine the required compatibility changes.
6. Verify runtime metadata selection for historical blocks.
7. Prepare regression fixtures for both runtime versions.
8. Propose independent current finalized-block ingestion.
9. Preserve separate head and historical continuity checkpoints.
10. Prevent unsupported runtime blocks from being silently skipped.

## Required deliverables

- Verified root-cause analysis.
- Exact source file and line references.
- Archive RPC request-budget analysis.
- Spec 494 compatibility assessment.
- Historical and current ingestion isolation design.
- Proposed code and configuration changes.
- Database migration requirements, if any.
- Regression and integration test plan.
- Recovery acceptance criteria.
- Implementation sequence.

## Restrictions

Do not interrupt Job 109 without explicit authorization.

Do not reset its cursor, delete recovered blocks, fabricate historical data, bypass provider rate limits, or advance continuity checkpoints over missing blocks.

Keep `execution_enabled=false`. No private keys, signing, broadcasting, live orders, or real-money transactions.

Perform the audit only. Do not modify code, dependencies, configuration, or database records until I explicitly approve the proposed recovery plan.

---

## Current recovery decision

Goal A remains incomplete. Recovery of 504 historical blocks demonstrates that at least part of the spec 492 historical ingestion path is functioning, according to the reported observations.

The immediate objective is to establish two independently functioning ingestion paths: a rate-limit-aware historical backfill worker and a spec 494-compatible current blockchain collector.

Until both paths are verified, downstream strategy validation and paper-trading acceptance should remain blocked.
