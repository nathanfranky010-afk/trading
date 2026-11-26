# P0 Emergency Mission — BTIS Runtime 497 Recovery and Permanent Automatic Runtime Adaptation

**Target:** Cursor Agent / Bittensor TAO ↔ Alpha research and paper-trading platform  
**Priority:** P0 — Current blockchain collection stopped  
**Initial authorized scope:** Phase 01 read-only investigation only  
**Execution mode:** Research and paper trading only; `execution_enabled=false`

## 1. Primary objective

Restore reliable live blockchain collection and eliminate recurring collector shutdowns caused by compatible runtime upgrades. Do not solve this incident merely by adding spec 497 to a hardcoded parser allowlist. Establish a metadata-driven runtime compatibility manager, independent raw acquisition where feasible, and durable recovery of missing or quarantined blocks.

The desired behavior is automatic detection, verification, registration and recovery for compatible runtime identities. Incompatible or insufficiently understood upgrades must remain fail-closed for canonical decoding and downstream research. Metadata compatibility alone does not establish economic-semantic compatibility.

## 2. Reported incident and baseline

The following observations were supplied by the operator and must be verified against the repository, database and logs. They are not independently certified results.

| Item | Reported state |
|---|---|
| Live collector | Stopped at 8:21 PM ET, November 25, 2026 |
| Last stored block | 9,587,022 |
| Failure block | 9,587,046 |
| Failure runtime | Spec 497 |
| Supported parser versions | 491–495 |
| Spec 496 | Not in reported supported set; actual chain exposure unknown |
| Spec 497 | Unsupported |
| Restart without repair | Expected to fail on the same runtime |
| Historical Job 1 | Unchanged; preserve its state and cursor |
| Real execution | Must remain disabled |

There are 23 intervening heights, 9,587,023–9,587,045 inclusive, between the reported last stored block and failure block. Investigate their actual persistence and completeness. The failure block itself makes 24 heights in the inclusive repair-investigation interval 9,587,023–9,587,046. Neither figure proves the number of missing canonical blocks. Determine the full affected range through the actual finalized head at recovery time.

A previous mission required automatic runtime adaptation after spec 495. Establish whether that work was implemented, partially implemented, inactive in the running collector, or not implemented. Do not assume the previous mission was completed.

## 3. Architectural direction

```mermaid
flowchart TD
    A[Finalized block discovery] --> B[Durable raw evidence acquisition]
    B --> C[Identify correct runtime context]
    C --> D{Verified runtime identity?}
    D -- Yes --> E[Load verified decoder and semantic adapters]
    D -- No --> F[Retrieve and verify metadata and runtime identity]
    F --> G[Structural and semantic compatibility checks]
    G --> H{All required checks pass?}
    H -- Yes --> I[Persist compatibility evidence and register decoder]
    I --> E
    H -- No or uncertain --> J[Quarantine affected decoding and alert]
    E --> K[Decode and reconcile required fields]
    K --> L[Atomic canonical persistence]
    L --> M[Advance verified contiguous completeness watermark]
    M --> N[BTAS and downstream readiness gates]
    J --> O[Preserve raw evidence and schedule authorized recovery]
    O --> F
```

Raw acquisition and canonical decoding are separate capabilities. A successfully stored raw block must not be counted as a fully decoded, complete market-data block. Independent historical jobs should continue when their runtime contexts and provider budgets permit.

## 4. Mandatory restrictions

- Keep `execution_enabled=false`; no private keys, signing, broadcasting, real orders or live trading.
- Do not interrupt, reset or repurpose historical Job 1 without explicit authorization.
- Do not delete existing blockchain data or reset checkpoints to conceal gaps.
- Do not blindly approve unknown runtime identities, including spec 497.
- Do not automatically execute AI-generated parser source code in production.
- Do not fabricate fields, validation evidence, prices, emissions, fees or other blockchain observations.
- Do not replace authoritative runtime spot prices with reserve-ratio approximations.
- Do not bypass provider quotas or rate limits.
- Do not bypass BTSS strategy validation, ML readiness gates or BTRS risk authorization.
- During Phase 01, do not change source files, dependencies, configuration, database records, schema, checkpoints, or running processes. Use authorized, bounded read-only diagnostics only. Do not launch a production collector as a diagnostic.
- Stop after Phase 01. Obtain explicit operator approval for the implementation scope and recovery actions.

## 5. Implementation roadmap

| Phase | Objective | Priority |
|---|---|---|
| 01 | Emergency root-cause investigation | P0 |
| 02 | Immediate verified spec 497 compatibility | P0 |
| 03 | Automatic runtime discovery | P0 |
| 04 | Dynamic parser architecture | P0 |
| 05 | Automatic compatibility-based registration | P0 |
| 06 | Independent raw data acquisition | P0 |
| 07 | Gap repair and collector recovery | P0 |
| 08 | Fault-tolerant worker supervision | P0 |
| 09 | Downstream runtime compatibility | P1 |
| 10 | Functional acceptance and operational evidence | P0 |

# Cursor Agent master specification

## Phase 01 — Emergency root-cause investigation (read-only)

### A. Reconstruct the incident

1. Locate the exact exception, traceback and termination path at the reported failure block.
2. Record the collector command, deployed code revision, configuration identity, worker identity and relevant logs without disclosing secrets.
3. Determine whether a supervisor attempted a restart or the worker exited permanently.
4. Identify all source files and functions responsible for runtime detection, decoding, registry selection, exception propagation and persistence.
5. Locate every hardcoded supported-version allowlist, including indirect restrictions in tests, schemas, configuration and downstream policy code.
6. Inspect the previous automatic adaptation mission's implementation status and whether the running process actually used any new code.
7. Determine why spec 497 was not automatically detected, validated and registered.

### B. Runtime transition evidence

1. Retrieve block-pinned runtime identities and metadata for the affected chain range using authorized requests.
2. Compare supported spec 495 against spec 497, and investigate spec 496 if it is present or relevant.
3. Identify actual finalized runtime transition heights. Do not assume spec 496 appeared on the affected finalized chain.
4. Distinguish block execution runtime context from post-block state runtime context at upgrades; confirm the proper context for events, extrinsics, storage and runtime calls individually.
5. Inspect metadata formats, SCALE decoding support, metadata caches and runtime API type definitions.
6. Compare runtime source changes or other reliable semantic evidence where necessary. Record unavailable evidence as a blocker rather than guessing.
7. Identify which required fields can be decoded dynamically and which depend on explicit semantic adapters.

### C. Persistence and gap diagnosis

1. Inspect every height in 9,587,023–9,587,046 and the relevant surrounding range.
2. Verify finalized hashes, stored records, raw evidence, required field coverage and duplicate/conflicting records.
3. Inspect pending batches, incomplete transactions, rollback behavior, buffers, and checkpoint commits.
4. Determine why the last stored height differs from the failure height.
5. Distinguish highest observed, highest raw-stored, highest canonical-stored, contiguous complete, and analytics-ready watermarks.
6. Capture Job 1's actual state, cursor, and recent progress without modifying them.
7. Determine the repair range, current backlog and availability of archive evidence.

### D. Permanent architecture and downstream dependency audit

1. Inspect runtime compatibility registry, metadata manager, parser selection, retry logic and worker supervision.
2. Investigate whether finalized headers, bodies, raw events, metadata and storage evidence can be acquired independently of semantic decoding.
3. Identify provider limits, retention constraints, storage growth and backpressure requirements.
4. Inspect BTAS, BTSS, BTBS, BTRS and BTPS for hardcoded version requirements and required market-data semantics.
5. Determine whether current ingestion and historical backfill can progress independently during runtime incidents.
6. Propose the fastest safe spec 497 recovery path and a permanent adaptation path. Identify any tradeoffs and approval dependencies.

### Phase 01 required deliverables

- Verified incident timeline and exact termination cause.
- Repository file paths, line references, functions and deployed implementation evidence.
- Inventory of all runtime-version dependencies and status of previous adaptation work.
- Runtime identity and metadata comparison, actual transition heights, and compatibility matrix by required field/capability.
- Economic-semantic change assessment, including unknowns.
- Exact gap/completeness report and checkpoint analysis.
- Job 1 preservation evidence.
- Proposed immediate recovery and permanent architecture; affected files, dependencies, database changes, configuration changes and migration/rollback plan.
- Mathematical and numerical methods where price, reserve, fee, swap or emission semantics are affected.
- Reproducible compatibility fixtures, regression plan, measurable acceptance criteria and proposed implementation sequence.
- Provider limitations, operational risks and explicit approval requests.

Use a finding table with columns: issue ID, severity, observed evidence, root cause, source file/line, proposed modification, test, acceptance criterion, blocker. Separate measured results from estimates and proposals.

**STOP after Phase 01. Do not implement or restart anything until explicitly approved.**

## Phase 02 — Immediate runtime 497 compatibility

After approval, compare the previously supported runtime with spec 497. Verify SCALE metadata, type definitions, storage keys and hashers, events, extrinsics, runtime API signatures and return types. Validate all required economic fields:

- TAO and Alpha reserves and numerical units.
- Authoritative runtime spot prices (including root and rounding behavior).
- Emissions and related fields previously obtained from dynamic information.
- Fee rates and actual fee semantics.
- Swap mechanisms and execution quote semantics.
- Staking, wallet-event and capital-flow interpretation.

Use block-specific evidence and representative fixtures, including upgrade-boundary blocks. Matching metadata layouts are necessary for many structural checks but insufficient to prove unchanged economic meaning. Investigate relevant runtime code differences and cross-check available authoritative outputs. If evidence is insufficient, quarantine the affected capability instead of approving it.

Register spec 497 only after approved compatibility checks pass. Investigate spec 496 if relevant to stored or missing history. A narrow emergency adapter may be justified, but do not mark the permanent mission complete on the basis of that patch.

## Phase 03 — Automatic runtime discovery

- Identify the chain and runtime context for every block requiring decoding.
- Use chain identity, spec version, metadata hash and runtime code identity where available; do not treat `specVersion` alone as a globally unique decoder key.
- Retrieve metadata in the correct block context. Handle runtime execution versus resulting state correctly.
- Validate metadata format and provenance; persist raw metadata and its hash.
- Deduplicate compatible metadata downloads and use a bounded cache with correct invalidation.
- Detect upgrades during ordinary finalized-block processing, including historical traversal.
- Persist discovered identities, first observed heights, validation state and evidence.
- Make registry state durable across process restarts.

Suggested registry fields (adapt to existing schema conventions): chain identity, runtime spec, code hash if available, metadata hash, metadata location, execution-context identity, first/last observed height, decoder version, semantic adapter version, policy version, capability compatibility, validation status, evidence references, timestamps and failure reason.

## Phase 04 — Dynamic parser architecture

Replace unnecessary version-specific decoding logic with metadata-driven SCALE resolution. Build or extend dynamic type registries and storage key resolution. Use explicit reviewed adapters where economic meaning cannot be derived from metadata. Preserve backwards compatibility for specs 491–495.

Create a required-capability contract identifying storage entries, type layouts, event variants, extrinsic types, runtime calls, units, precision, and semantic assumptions. Unknown required fields must produce explicit failures, not zero or null placeholders represented as complete data. Unknown irrelevant fields may be retained as raw evidence if existing contracts permit.

Provide deterministic tests for supported types, type-layout changes, missing required storage, changed event variants, changed economic meaning with unchanged layout, malformed metadata and historical runtime transitions.

## Phase 05 — Automatic parser registration

Implement an explicitly approved automatic compatibility policy. Proposed states: `DISCOVERED`, `METADATA_FETCHED`, `VALIDATING`, `COMPATIBLE`, `INCOMPATIBLE`, `QUARANTINED`. Map these to existing conventions.

For a new compatible runtime identity:

1. Verify provenance and context.
2. Execute deterministic structural and semantic checks using approved evidence and reviewed adapters.
3. Persist compatibility decision and policy/decoder versions atomically.
4. Register and activate the decoder for that identity and supported capabilities.
5. Resume affected decoding or collection from the verified checkpoint.

For an incompatible or uncertain runtime:

1. Record the exact missing evidence or failed check.
2. Preserve obtainable raw evidence.
3. Quarantine affected semantic data and prevent canonical promotion.
4. Alert the operator and retain an actionable incident record.
5. Reassess only when relevant evidence, a compatible adapter, or an approved policy change becomes available.

Do not automatically approve all higher version numbers. Structural checks alone are not an acceptable proof of economic equivalence. Automatic activation is restricted to the previously approved compatibility policy; any new semantic adapter requires review and regression testing. Registration must be concurrency-safe, idempotent and revocable, with downstream invalidation/re-evaluation procedures if compatibility evidence is later found incorrect.

## Phase 06 — Continuous raw data acquisition

Separate raw finalized-block acquisition from semantic decoding where technically feasible. Investigate collecting headers, hashes, bodies, encoded events, metadata and available block-pinned storage evidence without requiring a fully compatible economic decoder.

Persist chain identity, source, block hash, acquisition time, runtime context, payload digest and explicit field completeness. Design bounded queues and durable storage with retention, backpressure and recovery controls. Do not represent unavailable archive data as captured. Respect provider quotas and archive retention limits.

An unsupported semantic decoder should not unnecessarily stop independently obtainable raw evidence. If raw acquisition itself depends on unsupported behavior, report the limitation and preserve what can be reliably acquired. Canonical promotion remains gated by complete verification.

## Phase 07 — Gap repair and collector recovery

After compatibility is established and recovery is authorized:

1. Discover actual missing/incomplete intervals after 9,587,022 and any earlier unresolved gaps.
2. Recover the failed block and subsequent finalized blocks through the current head, as applicable.
3. Reprocess verified quarantined raw evidence before making redundant archive requests when safe.
4. Reconcile block identities and required fields against authoritative evidence.
5. Stage and promote complete records atomically with corresponding completeness updates.
6. Prevent duplicate canonical records and conflicting canonical hashes.
7. Resume current collection and run bounded repair independently of historical Job 1.
8. Preserve Job 1's cursor and existing historical records.

Maintain separate watermarks for raw acquisition, successful decoding, highest stored block, contiguous verified data and analytics readiness. Never advance a continuity checkpoint across unresolved gaps. A high stored head is not proof of continuous completeness.

Document how repair ranges, retries, checkpoint updates and runtime-boundary contexts remain correct after a process crash or restart.

## Phase 08 — Fault-tolerant worker supervision

| Failure | Required behavior |
|---|---|
| Temporary RPC/network error | Bounded retries with jittered backoff and provider budgets |
| Archive rate limit | Respect provider limits and retry guidance; avoid bursts |
| Metadata retrieval failure | Retry safely; retain raw data and unresolved compatibility state |
| Unknown runtime | Initiate discovery and validation; preserve raw evidence where feasible |
| Deterministic decoding failure | Quarantine and alert; no endless identical retries |
| Semantic incompatibility | Fail closed for affected capabilities until reviewed evidence permits recovery |
| Database transaction failure | Roll back consistently; retry only safe, idempotent operations |
| Worker restart | Restore durable registry, incident state and checkpoints |

Implement bounded resource usage and independent health/status reporting. Distinguish a healthy process from healthy data freshness and complete canonical output. Do not use a supervisor restart loop to mask a deterministic incompatibility.

## Phase 09 — Downstream runtime compatibility

Inspect and repair unnecessary hardcoded runtime-version dependencies in:

- BTAS — analytics, candles, flows, whale activity, liquidity, volatility and other features.
- BTSS — strategy evaluation, configuration lineage and signal publication.
- BTBS — point-in-time backtests and independent research evidence.
- BTRS — risk-context completeness, runtime-specific eligibility and policy authorization.
- BTPS — paper execution, swap simulation and virtual accounting.

Replace version-only eligibility with verified capability and economic-semantic compatibility where appropriate. Preserve explicit adapters where required. Do not allow incomplete data to satisfy readiness requirements. Preserve independent strategy validation, human governance, risk-policy approval, paper account arming and ML data gates. `execution_enabled=false` remains mandatory.

## Phase 10 — Functional acceptance and operational evidence

### Required tests

| ID | Test | Pass criterion |
|---|---|---|
| A01 | Actual spec 497 | Verified representative blocks decode and persist with all required fields |
| A02 | Existing runtimes | Regression fixtures for supported specs 491–495 pass |
| A03 | Spec 496 | Actual occurrence and relevant compatibility verified, or documented not applicable |
| A04 | Compatible unknown runtime fixture | Detect, fetch metadata, validate and register without manual allowlist edit |
| A05 | Incompatible runtime fixture | Quarantine; no canonical promotion or unauthorized downstream processing |
| A06 | Changed economics, same layout | Structural match alone cannot authorize semantic compatibility |
| A07 | Upgrade boundary | Correct execution/state context selected for each required operation |
| A08 | Raw acquisition | Obtainable evidence persists during semantic blockage, with explicit completeness |
| A09 | Gap repair | Actual missing intervals identified and resolved where evidence is obtainable |
| A10 | Checkpoint continuity | No contiguous watermark advances across unresolved gaps |
| A11 | Idempotent retry | No duplicated canonical records or effects |
| A12 | Crash recovery | Restart restores registry and checkpoints; incomplete transaction does not appear committed |
| A13 | Job 1 preservation | No unauthorized interruption, cursor reset or record mutation |
| A14 | Transient RPC failure | Bounded retries and successful recovery under test conditions |
| A15 | Deterministic failure | No endless restart/retry loop; actionable incident recorded |
| A16 | Downstream eligibility | Incomplete/incompatible data cannot pass analytics, strategy or risk gates |
| A17 | Numeric correctness | Runtime prices, reserves, emissions, fees and applicable swap semantics verified |
| A18 | Execution isolation | No private keys, signing, broadcasting or real orders; execution disabled |
| A19 | Operational recovery | Authorized live collector advances verified finalized data after repair |
| A20 | Sustained collection | Agreed observation period completed with measured freshness, throughput and continuity |

Use isolated compatible and incompatible runtime fixtures to demonstrate future-version behavior. Never invent actual future runtime metadata or treat fixture results as evidence of compatibility with a real runtime upgrade.

### Proposed operational targets

| Metric | Target |
|---|---|
| Runtime upgrade detection | First affected finalized-block processing attempt |
| Compatible-runtime recovery | Within 60 seconds under normal RPC conditions, subject to measured feasibility |
| Manual parser edits for compatible upgrades | Zero |
| Incorrectly accepted incompatible runtimes | Zero observed in acceptance suite; fail closed on uncertainty |
| Silent missing blocks | Zero |
| Duplicate canonical block records | Zero |
| Unauthorized Job 1 checkpoint resets | Zero |
| Sustained operational observation | At least 24 hours following authorized recovery |

These are engineering targets, not measured performance or guarantees. Measure recovery latency from detection through durable, verified canonical persistence. Report raw acquisition freshness and canonical completeness separately. Include retries and persistence in throughput measurement. If actual recovery or observation cannot be completed, label operational acceptance `BLOCKED` or `PENDING` with the precise reason.

## 6. Final delivery and definition of completion

Deliver implementation summary, changed files, migrations and rollback instructions, configuration contracts, registry/compatibility evidence, runtime transition fixtures, regression results, gap-repair proof, recovery commands, worker health metrics and remaining blockers. Separate fixture-based software acceptance from real-chain operational acceptance. Include before/after snapshots of Job 1 and all relevant watermarks.

The mission is not complete merely because spec 497 was added to an allowlist, tests passed on previously supported versions, a process was restarted, or raw headers continued arriving. Completion requires verified automatic handling of compatible unknown runtime identities, safe rejection of incompatible identities, correct canonical persistence and authorized operational recovery. Any unresolved evidence or unmet operational condition must remain explicit.

## 7. Development priority adjustment

1. BTIS automatic runtime adaptation and restoration of current data collection.
2. Historical/current completeness and verified checkpoints.
3. BTAS committed and fresh market features.
4. BTSS manual/AI strategy configuration — independent software development can continue.
5. BTBS independent strategy evaluation when sufficient eligible data is available.
6. BTRS and BTPS paper trading when data, eligibility, account arming and risk prerequisites are satisfied.

Do not block independent BTSS settings or paper-trading software development solely because the live collector has stopped. Actual current-market evaluation, learning and real-time paper trading remain subject to their readiness gates.

## 8. Initial Cursor instruction

Read this document completely. Execute **Phase 01 only**. Investigate why the previous automatic runtime adaptation requirement failed to prevent the spec 497 shutdown. Verify the actual runtime transition and the persistence status of the intervening blocks. Produce exact root causes, affected files, compatibility evidence, proposed changes, mathematical methods, regression tests and measurable acceptance criteria. Prioritize continuous live collection and preservation of historical data. Do not merely propose another manually maintained parser-version allowlist. Preserve Job 1 and existing checkpoints. Wait for explicit implementation approval. Keep `execution_enabled=false`.

---

**Specification limitation:** The repository, actual runtime metadata, database and collector logs have not been independently inspected in preparing this document. The incident baseline is operator-reported; architecture, registry fields, policy states and performance targets are proposals to verify during Phase 01.
