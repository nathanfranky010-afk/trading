# Goal A — BTIS Automatic Runtime Adaptation and Parser Compatibility

## Objective

Eliminate manual parser updates for compatible Finney runtime upgrades through automatic runtime detection, metadata retrieval, dynamic SCALE decoding, compatibility validation and decoder registration. Investigate spec 495 immediately while preserving historical decoding, data integrity and paper-trading governance.

## Reported baseline

- Current runtime: spec 495; parsers exist for 491–494 only.
- Job 1 is running at cursor 9,521,466. Collector unchanged.
- Tested live block: 9,580,419; historical block: 9,520,961.
- SubnetTAO and SubnetAlphaIn match runtime tao_in and alpha_in for all 129 subnets at both blocks; no missing subnet.
- Reserve ratio matches runtime spot price within 1 rao for 114 live and 113 historical subnets. Root netuid 0 runtime price is 1,000,000,000 rao versus approximately 4,000,000,000 ratio. Live netuid 15 runtime price is 15,589,707 versus ratio 15,589,698.
- Runtime spot price remains authoritative. Reserve maps omit emission fields from get_all_dynamic_info.

| Benchmark | Runtime calls | Reserve maps |
|---|---:|---:|
| Historical | 11.8 + 8.2 = 20.0 s | 1.8 + 1.8 = 3.6 s |
| Live | 0.7 + 0.4 = 1.1 s | 1.5 + 1.5 = 3.0 s |

Historical isolated call-time ratio: 5.56x; reduction: 82%. This is not a measured complete-block speedup. Two tested blocks do not establish equivalence across all runtimes.

## Retrieval policy

| Field | Historical | Live |
|---|---|---|
| TAO and Alpha reserves | Verified direct maps where beneficial | Runtime API |
| Spot price | Runtime API | Runtime API |
| Emissions and fees | Runtime API until equivalent storage reads verified | Runtime API |
| Metadata | Runtime-aware cache | Runtime-aware cache |
| Decoder | Automatic validated selection | Automatic validated selection |

## Cursor Agent master prompt

### Phase 01 — Repository audit ONLY

Do not modify code, dependencies, configuration, database records, checkpoints or running processes. Preserve Job 1.

#### A. Existing parser architecture

1. Locate runtime-specific parsers and registration for specs 491–494.
2. Identify hardcoded allowlists and unsupported-runtime rejection paths.
3. Inspect SCALE decoding, type registries and existing dynamic metadata support.
4. Identify runtime-specific semantic assumptions and storage key construction.
5. Inspect event, extrinsic and runtime API response decoding.
6. Distinguish genuinely version-specific code from metadata-driven components.
7. Inspect metadata caching and historical runtime selection.
8. Identify affected source files and tests.

#### B. Spec 495 compatibility

1. Retrieve spec 495 metadata using authorized read-only requests.
2. Compare specs 494 and 495 storage definitions, types, hashers, events, extrinsics and runtime API signatures/return types.
3. Compare required pool fields, price, fee and emission semantics.
4. Inspect runtime source changes where needed; metadata alone cannot establish economic equivalence.
5. Identify actual breaking changes and existing decoder compatibility.
6. Prepare compatibility fixtures and exact proposed changes.
7. Determine whether spec 495 can be registered automatically after validation. Do not merely add 495 to an allowlist.

#### C. Automatic adaptation architecture

Investigate automatic runtime identity detection, metadata retrieval and hashing, dynamic SCALE decoding, runtime-specific registries, storage and runtime API compatibility analysis, semantic validation, automatic registration, persistent evidence, upgrade notifications, quarantine and recovery.

#### D. Historical and live retrieval optimization

1. Preserve Job 1 and its cursor.
2. Inspect historical map reads and live runtime API retrieval.
3. Verify reserve equivalence across specs 491–495 where applicable, including precision and integer units.
4. Identify equivalent direct storage reads for emission fields.
5. Preserve authoritative runtime spot prices and required fee fields.
6. Identify redundant RPC calls; remove expensive calls only when complete equivalence is established.
7. Propose separate historical and live policies.
8. Benchmark complete-block throughput, including retries and persistence.
9. Preserve downstream analytics requirements.

#### Phase 01 deliverables

1. Verified parser architecture and hardcoded dependency inventory.
2. Spec 495 compatibility report, metadata/API differences and semantic findings.
3. Automatic adaptation feasibility and proposed architecture.
4. Proposed runtime registry schema.
5. Affected files, dependencies and migrations, with source references.
6. Historical/live optimization plan and benchmark methodology.
7. Regression test plan and measurable acceptance criteria.
8. Implementation sequence and unresolved blockers.

**STOP after Phase 01. Wait for explicit user approval before implementation.**

### Phase 02 — Runtime upgrade detection

Detect runtime identity for current and historical blocks using chain identity, spec version, metadata hash and runtime code identity where applicable. Do not assume specVersion alone uniquely identifies decoding requirements.

### Phase 03 — Automatic metadata retrieval

Retrieve metadata for unknown runtime identities. Pin requests to the correct historical block context. Validate provenance and format, persist raw metadata and cryptographic hash, and deduplicate identical metadata.

### Phase 04 — Runtime metadata registry

Proposed lifecycle: DISCOVERED, METADATA_FETCHED, VALIDATING, COMPATIBLE, INCOMPATIBLE, QUARANTINED. Record chain identity, spec version, metadata hash, runtime code identity where available, first observed block, decoder version, compatibility status, evidence, last successful decode and failures. Adapt to existing conventions.

### Phase 05 — Dynamic SCALE decoding

Resolve supported types dynamically. Preserve explicit semantic adapters where metadata cannot establish meaning. Never silently default unknown required fields.

### Phase 06 — Automatic compatibility analysis

Compare storage entries, hashers, type layouts, events, extrinsics, runtime API signatures, required return fields, numeric units and economic semantics. Classify compatible, incompatible or requiring further evidence. Structural equivalence alone is insufficient.

### Phase 07 — Storage compatibility

Resolve supported storage definitions from metadata. Detect renamed, removed or changed entries. Verify direct reserve maps against canonical runtime responses. Do not promote incompatible layouts automatically.

### Phase 08 — Event and extrinsic compatibility

Validate decoding across runtime transitions. Preserve swap, staking, wallet and whale semantics. Do not silently discard unknown events affecting required data.

### Phase 09 — Runtime API compatibility

Validate methods and return structures. Preserve authoritative spot prices, emissions and fees. Use version-aware adapters as needed. Detect semantic changes even when types remain unchanged.

### Phase 10 — Automatic parser registration

Automatically register compatible identities after approved deterministic checks pass. Once the compatibility policy is explicitly approved, compatible upgrades should require no manual allowlist edit or per-version approval. Unverified or breaking semantic changes remain fail-closed. Never execute arbitrary generated production code.

### Phase 11 — Historical runtime boundaries

Select the correct decoding context for every block, distinguishing execution context from post-block state metadata. Preserve specs 491–494 and add verified 495 support. Test forward and backward traversal across upgrades.

### Phase 12 — Historical and live retrieval optimization

Historical: prefer verified direct reserve maps where beneficial; retain authoritative prices, emissions and fees. Remove runtime calls only after complete equivalence is established.

Live: retain faster runtime calls where appropriate; prioritize finalized-head freshness and isolate historical workloads.

### Phase 13 — Quarantine and automatic recovery

Preserve available raw evidence, record unsupported runtime identities, quarantine affected decoded data, prevent incomplete canonical promotion and checkpoint advancement over gaps, alert operators, and continue independent compatible historical jobs. Resume automatically once compatibility is verified. Avoid endless retries for deterministic decoding failures.

### Phase 14 — Regression and downstream integration

Verify BTIS canonical storage, BTAS analytics, BTSS signals, BTBS backtesting, BTRS risk and BTPS paper trading. Preserve historical evidence and point-in-time correctness. Prevent incompatible data entering certified research.

### Phase 15 — Continuous runtime adaptation acceptance

- [ ] Verified spec 495 decoding.
- [ ] Continued compatibility with specs 491–494.
- [ ] Automatic detection of unknown runtime identities.
- [ ] Automatic metadata retrieval, persistence and caching.
- [ ] Dynamic SCALE decoding and automatic compatible registration.
- [ ] No manual allowlist changes for simulated compatible future upgrades.
- [ ] Correct rejection of incompatible future upgrades.
- [ ] Correct decoding at runtime boundaries.
- [ ] Durable restart recovery and preservation of Job 1 progress.
- [ ] No silent data loss or incorrect reserve-ratio price substitution.
- [ ] Complete required emission and fee fields.
- [ ] Measured historical ingestion improvement without live performance regression.
- [ ] Successful downstream compatibility and complete audit evidence.
- [ ] Execution remains disabled.

## Proposed performance objectives

- Detect new runtime on the first finalized-block ingestion attempt using it.
- Target compatible-upgrade recovery within 60 seconds under normal RPC conditions, subject to benchmarking.
- Zero manual parser changes for compatible metadata-only upgrades.
- Zero incorrectly accepted incompatible runtimes in acceptance tests.
- Preserve all verified historical versions.
- Measure complete-block throughput including retries and persistence.

These are proposed engineering targets, not guaranteed results.

## Expected future behavior

| Scenario | Behavior |
|---|---|
| Compatible upgrade | Automatically validate, register and continue |
| Supported type-layout change | Dynamically resolve and validate |
| Incompatible storage change | Quarantine and alert |
| Changed economic semantics | Require verified semantic adaptation |
| Older historical block | Select correct decoder automatically |
| Temporary metadata RPC failure | Retry within provider limits |
| Restart | Reload verified registry |
| Upgrade during backfill | Continue independent compatible historical processing |

## Mandatory restrictions

- Keep execution_enabled=false; no private keys, signing, broadcasting or live trading.
- Do not interrupt Job 1 without authorization, reset cursors or delete historical records.
- Do not bypass provider rate limits, fabricate fields or blindly accept unknown runtimes.
- Do not replace runtime spot prices with unverified formulas.
- Do not automatically deploy unreviewed generated code.
- Do not bypass strategy or risk governance.
- No changes before explicit Phase 01 approval.

## Initial instruction to Cursor

Execute Phase 01 only. Prioritize eliminating hardcoded parser-version dependencies and establishing whether spec 495 can be supported through automatic metadata-driven compatibility validation. Design the permanent solution rather than adding another manually maintained parser. Preserve Job 1 and all historical data. Provide verified findings, affected files, proposed changes, regression tests and measurable acceptance criteria. Wait for explicit approval before implementation.

## Final engineering direction

Replace `runtime version → manually implemented parser` with `runtime identity → automatic metadata retrieval → dynamic decoding → compatibility validation → automatic registration`.

The repository has not been independently inspected. Automatic adaptation feasibility and exact implementation requirements remain subject to the Phase 01 audit. The goal is continuous collection across compatible upgrades, not unconditional acceptance of every future runtime.
