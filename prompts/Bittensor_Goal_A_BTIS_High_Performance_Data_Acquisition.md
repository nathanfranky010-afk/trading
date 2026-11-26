# Goal A — BTIS High-Performance Data Acquisition and Multi-Source Architecture

## Recovery assessment

The public archive collector reconstructs historical state one block at a time. The expensive historical pool-state `state_call` is the reported bottleneck. Increasing concurrency to 24 blocks was rejected by the provider. Separate current ingestion from historical acquisition; reduce redundant requests and benchmark alternative sources without sacrificing canonical completeness.

| Metric | Baseline |
|---|---:|
| Historical workload | 52,436 blocks |
| Collection time | 20 seconds/block |
| Chain interval | 12 seconds/block |
| Collection capacity | 4,320 blocks/day |
| Chain production | 7,200 blocks/day |
| Daily backlog growth if sharing one worker | 2,880 blocks |
| Historical concurrency | 1 |
| Retry backoff | 15 seconds to 10 minutes |

At this rate a single oldest-first worker cannot catch up. The fixed workload takes approximately 12.14 days, excluding additional retry delays.

## Professional data acquisition approaches

Professional traders may use private nodes, commercial indexed APIs, real-time subscriptions, or hybrid architectures. Individual whale infrastructure is not known. Whale research primarily needs successful swaps, wallet activity, transaction size relative to liquidity, accumulation/distribution, and price impact. Events alone may omit emissions and other runtime-driven reserve changes.

### Candidate providers

- Taostats: https://taostats.io/docs/api-reference/subnets — investigate historical pools, swaps, trades, stake events, slippage, subnet history and hyperparameters. Verify actual resolution: sampled history is not exact per-block history.
- Bittensor.ai: https://bittensor.ai/docs/ — investigate historical candles, pool trades, reserves, decoded blocks/events, historical storage and fee information. Verify coverage, quotas, prices and semantics.
- Private nodes: https://www.bittensor.com/docs/guides/running-a-node — verify current requirements before deployment.

Suggested infrastructure planning targets (not guaranteed requirements): lite node 4–8 CPU cores, 16–32 GB RAM, 256–512 GB NVMe; archive node 8–16 cores, 64 GB RAM, 8 TB NVMe. Verify actual chain size, synchronization time, Ubuntu compatibility and growth. Private infrastructure removes shared public quotas, not all resource constraints.

## Optimization opportunities

| Current operation | Investigation |
|---|---|
| Runtime and metadata requests | Runtime-aware caching and transition detection |
| Block body and events | Fetch once, persist evidence, decode locally |
| All-subnet pool state | Equivalent block-pinned bulk storage reads |
| Alpha prices | Verified local derivation where supported |
| Fee rates | Verified change detection and caching |
| Historical state calls | Indexed bulk import or private archive |

Investigate `state_getStorage`, `state_queryStorageAt`, `state_getKeysPaged`, `state_getRuntimeVersion`, `state_getMetadata`, `chain_getBlock`, `chain_subscribeFinalizedHeads`, and `state_subscribeStorage`. Direct storage reads are not automatically equivalent to runtime APIs. Do not assume reserve ratios always represent executable prices.

### Data frequency

- Every block: identity, finality, successful swaps, relevant wallet activity; pool reserves and prices where block-level strategies require them.
- Derived from complete events: volume and net TAO flow, subject to semantic verification.
- Runtime transitions or verified changes: metadata and fee parameters.
- Strategy-dependent periodic snapshots: descriptive subnet data, wallet distribution, candles.

### Throughput scenarios

| Seconds/block | Fixed 52,436-block workload |
|---:|---:|
| 20 | 12.14 days |
| 12 | 7.28 days |
| 5 | 72.83 hours |
| 2 | 29.13 hours |
| 1 | 14.57 hours |
| 0.5 | 7.28 hours |

These are hypothetical effective rates, not measured guarantees. Count retries and all required processing in benchmarks.

## Proposed architecture

```text
Private lite node / Indexed APIs / Private archive / Public RPC fallback
                              |
                  BTIS provider abstraction
                              |
           Live worker / Bulk importer / Repair worker
                              |
            Normalization and independent verification
                              |
        PostgreSQL raw evidence, canonical data, checkpoints
                              |
                  BTAS -> BTSS -> BTBS -> BTRS -> BTPS
```

Optimize existing RPC calls first; benchmark indexed providers; establish private current-state infrastructure; import sufficiently complete history in bulk; use archive reads for missing fields and verification. Preserve existing downstream architecture.

---

# Cursor Agent master prompt

## Objective

Transform BTIS from a slow, public-archive-dependent historical collector into a high-performance, reliable, multi-source blockchain data acquisition system.

Preserve the existing repository architecture, canonical data semantics, historical integrity, research reproducibility, and paper-trading safety boundaries.

## Reported performance baseline

- Historical workload: 52,436 blocks.
- Effective collection time: approximately 20 seconds per block.
- Chain block interval: approximately 12 seconds.
- Historical throughput: approximately 4,320 blocks per day.
- Blockchain production: approximately 7,200 blocks per day.
- Previous concurrency of 24 blocks was rejected by the archive provider.
- Current archive collection concurrency: one block.
- Primary bottleneck: historical pool-state state_call.
- Retry backoff: 15 seconds, increasing to 10 minutes.
- Runtime spec 494 compatibility remains unresolved.
- Job 109 historical recovery remains incomplete.

Do not assume these reported observations establish the complete root cause.

## Phase 01 — Repository audit and performance investigation ONLY

Do not modify source code, dependencies, configuration, database records, job checkpoints, or running processes.

### A. Existing collector profiling

1. Trace the complete per-block ingestion sequence.
2. Identify every RPC method invoked.
3. Measure request counts per block.
4. Separate transport latency, server execution latency, decoding latency, database latency, and retry delays.
5. Identify the most expensive chain calls.
6. Inspect historical pool-state runtime API calls.
7. Identify redundant runtime and metadata requests.
8. Inspect duplicate price and fee queries.
9. Inspect database insertion and transaction overhead.
10. Determine effective sustained throughput, including retries.

### B. Trading-data requirements

1. Identify every BTIS output consumed by BTAS.
2. Identify candle, flow, whale, liquidity, and strategy dependencies.
3. Classify fields requiring exact per-block observations.
4. Classify fields that can be derived locally.
5. Classify fields that can be cached with reliable invalidation.
6. Classify fields that can be obtained through periodic snapshots.
7. Identify all runtime-driven state changes not captured by swap events.
8. Preserve point-in-time correctness.
9. Do not remove required data merely to improve throughput.

### C. External indexed data providers

Investigate:

- https://taostats.io/docs/api-reference/subnets
- https://bittensor.ai/docs/

For each provider, evaluate:

1. Historical block coverage.
2. Exact block-level resolution.
3. Pool-state completeness.
4. TAO and Alpha reserves.
5. Runtime price semantics.
6. Trade and swap events.
7. Whale activity.
8. Fee and swap mechanism history.
9. Block hashes and timestamps.
10. Pagination and bulk retrieval.
11. Rate limits and subscription costs.
12. Data availability latency.
13. Runtime spec 494 coverage.
14. Historical correction policies.
15. Data usage and storage permissions.
16. Compatibility with BTIS canonical schemas.

Do not purchase subscriptions or consume billable resources without authorization.

Do not represent sampled snapshots as complete per-block data.

### D. Private node feasibility

Evaluate private lite and archive node deployment.

Reference: https://www.bittensor.com/docs/guides/running-a-node

Inspect:

- Existing Ubuntu server resources.
- CPU, RAM, NVMe capacity, and network.
- Installation dependencies.
- Node synchronization duration.
- Runtime compatibility.
- Private RPC security.
- Storage growth.
- Deployment and maintenance costs.
- Expected historical state-read performance.

Do not deploy nodes before approval.

### E. RPC optimization

Investigate whether expensive historical runtime calls can be safely replaced or reduced through:

- state_getStorage
- state_queryStorageAt
- state_getKeysPaged
- Runtime metadata caching
- Block-pinned bulk storage queries
- Local decoding
- Verified local price calculations
- Event-based reconstruction
- Runtime-aware state-change detection

Verify semantic equivalence against canonical runtime responses.

Do not assume reserve-ratio calculations are valid for every swap mechanism.

Respect runtime transition boundaries and provider request budgets.

## Phase 01 deliverables

Provide:

1. Verified ingestion call graph.
2. Per-RPC performance breakdown.
3. Root-cause analysis with file and line references.
4. Redundant request inventory.
5. Trading-data dependency matrix.
6. Provider compatibility matrix.
7. Historical data coverage assessment.
8. Private node hardware feasibility.
9. Infrastructure and subscription cost estimates.
10. Proposed optimization opportunities.
11. Proposed multi-source ingestion architecture.
12. Database schema and migration requirements.
13. Benchmark plan.
14. Regression and reconciliation test plan.
15. Detailed implementation sequence.

STOP after Phase 01 and wait for explicit approval.

## Phase 02 — Detailed RPC benchmarking

Measure representative historical blocks, different subnet activity levels, and relevant runtime versions.

Include p50, p95, p99 latency, successful throughput, timeout rate, and retry time.

Use authorized request budgets.

## Phase 03 — Data classification

Establish exact required fields and sampling frequencies for every downstream research feature.

Maintain separate completeness states for blocks, events, pool state, prices, and fees.

## Phase 04 — Taostats benchmark

Evaluate authorized bulk historical retrieval and canonical data normalization.

Verify actual historical resolution and coverage.

## Phase 05 — Bittensor.ai benchmark

Evaluate equivalent data coverage, throughput, normalization, and reconciliation.

## Phase 06 — Private lite-node feasibility

Design a private, low-latency current-state RPC deployment.

Preserve finalized-head tracking and runtime compatibility.

## Phase 07 — Private archive-node feasibility

Design sustainable historical state retrieval infrastructure.

Compare synchronization costs against external indexed datasets.

## Phase 08 — Native RPC optimization

Implement verified request reduction, runtime-aware caching, storage-query optimization, and local computation.

Preserve canonical equivalence.

## Phase 09 — Multi-source provider abstraction

Establish interchangeable provider adapters with explicit capability declarations, provenance, health, and rate budgets.

Prevent silent fallback to semantically incompatible data.

## Phase 10 — Bulk historical importer

Implement restart-safe, idempotent historical import.

Use staging, verification, normalization, and atomic canonical promotion.

Never mark incomplete data as fully recovered.

## Phase 11 — Independent real-time collector

Implement current finalized-block ingestion independently of historical backfill.

Restore spec 494 compatibility.

Maintain separate current-head, historical continuity, and data-completeness checkpoints.

## Phase 12 — Adaptive scheduling

Implement bounded concurrency, rate-limit-aware scheduling, exponential backoff with jitter, and circuit breakers.

Do not bypass provider restrictions.

## Phase 13 — Independent data reconciliation

Compare imported records with authoritative blockchain evidence.

Verify block identity, pool reserves, events, runtime semantics, precision, timestamps, and historical completeness.

Quarantine conflicting data.

## Phase 14 — Downstream integration

Ensure BTAS and BTSS consume only appropriate verified and committed data.

Respect historical gaps and strategy lookback requirements.

Preserve existing analytics, signals, and governance evidence.

## Phase 15 — Performance and functional acceptance

Benchmark the representative ingestion workload.

Proposed initial performance targets:

- Minimum sustained historical throughput greater than blockchain production.
- Preferred historical throughput: at least 0.5 complete blocks per second.
- Stretch target: at least 1 complete block per second.
- Measure all retry and processing overhead.
- Current ingestion must keep pace with finalized block production.
- Historical backfill must not starve current ingestion.
- No silent missing blocks or missing required fields.
- No duplicate canonical records.
- No unresolved material discrepancies in verified samples.
- Successful runtime spec 494 decoding.
- Durable restart recovery.
- Verified downstream compatibility.

Treat performance targets as engineering objectives, not guaranteed provider capabilities.

A block counts toward complete-block throughput only when every required field has been durably stored and verified to the applicable standard.

## Mandatory restrictions

- Keep execution_enabled=false.
- No signing, private keys, broadcasting, or live trading.
- No destructive production tests.
- No unauthorized subscriptions or infrastructure purchases.
- No bypassing provider rate limits.
- No fabricated data.
- No silent replacement of exact data with approximate snapshots.
- No checkpoint advancement over unresolved gaps.
- No forced strategy validation.
- No BTRS bypass.
- No modification before Phase 01 approval.

## Initial instruction

Execute Phase 01 only.

Determine whether the 20-second-per-block bottleneck can be eliminated through better data sources, direct storage reads, reduced redundant RPC calls, local processing, private infrastructure, or a hybrid architecture.

Provide measured evidence rather than theoretical performance claims.

Prioritize practical improvements that restore current blockchain ingestion and accelerate historical data acquisition without compromising data integrity.

Wait for explicit approval before implementation.
