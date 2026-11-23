# MISSION 31 — Quantitative Trading Platform Data Quality, Historical Integrity & Independent Market Data Certification

**Platform:** Bittensor TAO ↔ Alpha Quantitative Trading Platform  
**Status:** Proposed development specification; repository implementation not yet verified.  
**Mandatory safety:** `execution_enabled=false`; no private keys, signing, broadcasting, live orders, or live-money trading.

## Mission overview

Mission 31 establishes a Market Data Quality, Historical Reconstruction & Independent Data Certification Framework. It asks: **How can we prove that historical and real-time data used by trading strategies is complete, accurate, reproducible, temporally correct, and independently verified?**

The system must identify missing observations, duplicates, conflicting sources, stale or out-of-order records, incorrect timestamps, revised history, inconsistent subnet identities, and lookahead contamination. It must preserve original observations, support auditable reconstruction, independently certify datasets, and invalidate downstream results affected by defective data.

Missions 06–30 are prior *specifications*, not proof of implementation. Cursor must inspect the repository and confirm what exists.

## 1. Mission objectives

- Audit blockchain and market data quality comprehensively.
- Verify canonical finalized-chain history and reconstruct historical datasets.
- Detect missing, duplicate, conflicting, stale, and out-of-order observations.
- Reconcile independent data sources where trustworthy alternatives exist.
- Verify subnet identity, lifecycle, and historical metadata consistency.
- Validate TAO ↔ Alpha price, reserves, liquidity, swap and staking flows.
- Enforce point-in-time availability and prevent lookahead bias.
- Apply versioned corrections without destroying original evidence.
- Preserve dataset provenance, lineage, fingerprints, and reproducibility.
- Measure quality and classify anomalies with evidence.
- Independently certify datasets with revocable, scoped decisions.
- Invalidate affected research, strategies, risk evidence, and paper-trading dependencies.
- Provide PostgreSQL schemas, APIs, dashboards, incidents, and audit trails.
- Test corruption, recovery, and end-to-end data-to-decision correctness.

## 2. Target architecture

```text
Bittensor data sources
  Finalized blocks | subnet metadata | TAO/Alpha pools | swaps | staking | RPC
                               |
                 Immutable raw observation evidence
                               |
       Canonical chain checks + independent source reconciliation
                               |
                 MISSION 31 DATA CERTIFICATION ENGINE
         +----------------+----------------+----------------+
         | Quality checks | Temporal / PIT | Lineage & repair|
         +----------------+----------------+----------------+
                               |
            Independent certification + revocation + audit
                               |
                    Certified consumption gates
                BTAS | BTSS | BTBS | BTRS | BTPS | Agents
```

Original observations remain traceable. Corrections are explicit versioned events. Certification cannot override BTRS, governance, or execution restrictions.

## 3. Fifteen development phases

| Phase | Workstream | Primary objective |
|---|---|---|
| 01 | Repository & Data Quality Readiness Audit | Verify real pipelines, schemas, source contracts, prior mission status, and gaps; **audit only** |
| 02 | Data Quality Architecture & Contracts | Canonical observations, provenance, temporal semantics, quality policies and state models |
| 03 | Blockchain Canonical History Verification | Chain identity, finality, reorgs, continuity, checkpoints, replay |
| 04 | TAO/Alpha Market Data Integrity | Prices, reserves, liquidity, swaps, staking, precision and protocol versions |
| 05 | Subnet Identity & Lifecycle Consistency | Netuid history, registration, metadata changes, historical identity |
| 06 | Point-in-Time & Temporal Integrity | Event, observation, availability and processing times; no future leakage |
| 07 | Independent Source Reconciliation | Cross-source evidence, reference calculations, conflict resolution |
| 08 | Historical Corrections & Reconstruction | Immutable originals, versioned corrections, deterministic replay |
| 09 | Dataset Provenance & Lineage | Fingerprints, transformations, dependencies and traceability |
| 10 | Data Quality Metrics & Anomaly Detection | Completeness, uniqueness, freshness, consistency, outliers, incidents |
| 11 | Independent Dataset Certification | Scoped policies, reviewer separation, expiration, revocation |
| 12 | Downstream Invalidation & Recovery | Impact propagation to features, signals, backtests, risk, paper and research |
| 13 | PostgreSQL, API & Data Quality Dashboard | Registry, quality records, certification, correction and operational views |
| 14 | Data Corruption & Adversarial Testing | Deterministic failure, conflict, reorg, PIT and recovery scenarios |
| 15 | End-to-End Historical Data Certification | Independent verification of the complete data-to-decision chain |

## 4. Data integrity lifecycle

`CAPTURE ORIGINAL OBSERVATIONS → VERIFY CANONICAL HISTORY → VALIDATE MARKET DATA → VERIFY TEMPORAL AVAILABILITY → RECONCILE EVIDENCE → CERTIFY VERSIONED DATASET → ENFORCE CONSUMPTION GATES → MONITOR / CORRECT / RECERTIFY`

Any failed critical validation blocks certification. Certification binds dataset version, chain, block range, temporal rules, evidence, and reviewer scope.

## 5. Bittensor-specific validation matrix

| Category | Required validation |
|---|---|
| Blocks | Chain identity, hash, parent continuity, finality |
| Subnets | Netuid, registration, lifecycle, metadata history |
| TAO/Alpha prices | Applicable price formula, units, reserve relationships, historical consistency |
| Liquidity / reserves | Pool state, arithmetic invariants, event-to-state reconciliation |
| Swaps / staking | Event identity, ordering, duplicates and state effects |
| Emissions / rewards | Chain-derived accounting and protocol-version compatibility |
| Timestamps | Event, observation, ingestion, availability, finality |
| RPC | Endpoint provenance, disagreement, staleness, malformed responses |
| Derived features | Input fingerprints, code version, point-in-time availability |
| Research datasets | Exact source versions, transformations, certification and invalidation |

**Never assume one formula or subnet metadata version applies to all historical periods.** Verify against the chain/runtime version and repository.

## 6. Point-in-time integrity contract

Distinguish:

1. **Event time:** when the underlying event occurred.
2. **Observation time:** when the source/platform observed it.
3. **Availability time:** when a strategy or workflow could legitimately know it, considering finality and publication/ingestion rules.
4. **Processing time:** when the platform ingested or transformed it.

For a decision at time `t`, every input must have been legitimately available by `t`. A later correction must not retroactively become an earlier-known input. Preserve this across backfills, restores, replays, and caches.

## 7. Certification states and required bindings

Normal flow: `UNVERIFIED → VALIDATING → VERIFIED → CERTIFIED`.

Additional states: `INCOMPLETE`, `CONFLICTED`, `QUARANTINED`, `REJECTED`, `EXPIRED`, `REVOKED`.

Certificates bind immutable dataset identity/fingerprint, chain identity, finalized block range, source and transformation versions, quality policy, reconciliation evidence, PIT semantics, authorized independent reviewer, timestamps, scope, and revocation status. Derived datasets do not automatically inherit certification after material changes.

---

# CURSOR AGENT MASTER DEVELOPMENT PROMPT

## Role

Act as a principal Bittensor blockchain engineer, Python data platform architect, PostgreSQL data integrity specialist, quantitative market data engineer, historical reconstruction specialist, point-in-time research validation engineer, distributed systems engineer, independent dataset certification reviewer, and quantitative trading risk architect.

## Primary objective

Design and integrate comprehensive market data quality, historical integrity, deterministic reconstruction, and independent dataset certification into the existing Bittensor TAO ↔ Alpha quantitative trading platform. Detect missing, duplicated, conflicting, stale, out-of-order, corrupted, and temporally invalid observations. Preserve original evidence, use versioned corrections, independently certify datasets, and prevent contaminated inputs from silently influencing signals, backtests, research, risk, or paper trading.

### Phase 01 — Repository and data quality readiness audit (NO CODE CHANGES)

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, BTES.
2. Review architecture and established development principles.
3. Inspect Missions 12–30 specifications **and verify actual implementation evidence**.
4. Verify blockchain sources, chain identity, RPC configurations, finality, checkpoints and reorg handling.
5. Inspect PostgreSQL raw observation schemas, constraints, indexes, migrations and retention.
6. Inspect subnet identities, lifecycle and historical metadata.
7. Inspect TAO/Alpha prices, reserves, liquidity, swaps, staking and numerical units.
8. Inspect event, observation, processing and availability timestamp semantics.
9. Inspect ingestion retries, deduplication, backfills, replays and corrections.
10. Inspect BTAS feature lineage, recomputation and cache invalidation.
11. Inspect BTSS signals, strategy data contracts and PIT enforcement.
12. Inspect BTBS datasets, backtest determinism and reproducibility.
13. Inspect BTRS data freshness and authority; BTPS prices, fills and virtual ledger.
14. Inspect research agents, certification, observability, incidents, recovery and release gates.
15. Identify data integrity gaps, root causes, affected files and downstream contamination paths.
16. Propose architecture, schemas, verification methods, tests, governance and staged implementation.
17. Submit an audit report and **wait for explicit user approval** before changing code.

### Phase 02 — Data quality architecture and contracts

Define critical data domains; canonical observation contracts; source/chain/block/event identity; timestamps and availability; versioned quality policies; severity and quarantine; certification states; fingerprints; lineage; consumption gates; evidence retention and audit. Reuse verified repository models.

### Phase 03 — Blockchain canonical history verification

Verify chain identity, block hashes and parents, finality, canonical selection, reorg detection/evidence, missing/duplicate blocks, checkpoint reconciliation, historical backfills, endpoint disagreements, finalized-range certification, deterministic replay and independent chain validation. Never treat unfinalized evidence as finalized.

### Phase 04 — TAO/Alpha market data integrity

Validate price units, versioned formulas, reserves, liquidity arithmetic, swap and staking/unstaking events, reconstructed market state, duplicates, missing/out-of-order events, precision, subnet-specific and protocol-version rules, independent reference calculations and anomaly classification. Never fabricate missing market state.

### Phase 05 — Subnet identity and lifecycle consistency

Track netuid identity, registration, lifecycle events, historical metadata, identity conflicts, state availability, metadata provenance, changes, event reconciliation, missing lifecycle evidence, incompatible metadata, subnet-specific validation, reconstruction and independent checks. Never apply current metadata silently to history.

### Phase 06 — Point-in-time and temporal integrity

Track event/observation/availability/processing times, finality-aware availability, late arrivals, correction availability, backfill labeling, out-of-order processing, timezone normalization, clock skew, lookahead tests, temporal query contracts, feature availability and decision-time verification.

### Phase 07 — Independent source reconciliation

Build source registry, trust assumptions, endpoint provenance, independent calculations, cross-source comparisons, conflict classifications, tolerance/precision policies, disagreement evidence, missing-source handling, reference versions, independent reviewers, audit, fail-closed conflicts and reconciliation certification. Correlated RPC endpoints are not automatically independent proof.

### Phase 08 — Historical corrections and reconstruction

Preserve immutable originals; append correction events with reason and provenance; version datasets; support deterministic, idempotent replay, checkpoints, approval policy, reconstruction evidence, dependency reprocessing, cache invalidation, fingerprint updates, independent verification and correction audit. Never silently overwrite evidence.

### Phase 09 — Dataset provenance and lineage

Registry, source dependencies, transformation versions, feature/research/signal/backtest/risk/paper lineage, content fingerprints, dependency graphs, version compatibility, lineage completeness, invalidation propagation and provenance APIs. Certification must support independent reproduction.

### Phase 10 — Data quality metrics and anomaly detection

Completeness, uniqueness, freshness, temporal consistency, referential integrity, source disagreement, chain continuity, arithmetic invariants, outliers, workload-aware thresholds, quality policies, severity, false positives, incident correlation and evidence reports. No anomaly alerts does not prove correctness.

### Phase 11 — Independent dataset certification

Versioned policies; dataset fingerprint, chain and block-range bindings; source provenance; PIT requirements; thresholds; independent reconciliation; reviewer authorization and separation; decisions, expiration, revocation, material-change invalidation and audit. Producers cannot self-certify.

### Phase 12 — Downstream invalidation and recovery

Trace affected features, signals, backtests, research, portfolio decisions, risk decisions and paper-trading records; revoke dependent certifications; restrict unsafe research/paper flows; require approved reprocessing, independent revalidation and human governance. Never silently rewrite historical paper decisions.

### Phase 13 — PostgreSQL, API and dashboard

Implement or extend source registry, chain verification, market validation rules, subnet lifecycle, temporal availability, reconciliation, quality metrics, anomalies, correction events, reconstruction jobs, dataset fingerprints/lineage, certification policies/certificates/revocations, downstream invalidation, evidence, incidents and audit trails.

Dashboard views: quality overview; source health; canonical history; missing/duplicate observations; market integrity; subnet lifecycle; PIT; reconciliation; corrections; reconstruction; lineage; scores; anomalies; certification; contamination impact; reprocessing approval; independent verification; audit. Distinguish observed, verified, reconstructed, certified, quarantined and invalidated data.

### Phase 14 — Data corruption and adversarial testing

Use isolated deterministic fixtures for missing blocks, duplicates, conflicting hashes, reorgs, RPC disagreements, stale responses, malformed market data, invalid reserve arithmetic, wrong units, out-of-order swaps, metadata conflicts, late observations, post-backtest corrections, lookahead features, cache contamination, corrupted fingerprints, forged certificates, unauthorized corrections, incomplete invalidation and interrupted reconstruction. No destructive production tests.

### Phase 15 — End-to-end historical data certification

Independently verify raw provenance, canonical chain and finality, subnet history, TAO/Alpha arithmetic, reconciliation, missing/duplicate detection, PIT correctness, correction traceability, deterministic reconstruction, fingerprints, feature/signal/backtest/research lineage, BTRS freshness, BTPS pricing and ledger, independent certification, revocation, invalidation, PostgreSQL/API/dashboard, security/governance, regression tests and execution safety.

## Strict engineering and governance rules

- Preserve established architecture; verify prior implementation rather than assuming it.
- Reuse existing verified data, monitoring, security, governance and recovery components.
- Never fabricate missing observations, timestamps, market prices or certification evidence.
- Never silently overwrite original observations or historical paper-trading records.
- Prevent PIT leakage in research, analytics, backtesting and downstream decisions.
- Do not certify incomplete/conflicted data as valid.
- Do not mistake correlated RPC endpoints for independent evidence.
- Preserve BTRS authority, human approvals, least privilege and separation of duties.
- Agents may diagnose and propose but may not self-certify, approve or activate strategies.
- No automatic increase in risk, unauthorized production correction or destructive production test.
- Missing telemetry or validation evidence must not be treated as healthy.
- Keep `execution_enabled=false` at all times; no keys, signing, broadcasting or live trading.
- **Phase 01 is audit only; do not modify any code until explicit approval.**

## Initial Cursor instruction — paste to start

Read this entire Mission 31 document as the master specification. Begin with **Phase 01 — Repository and Data Quality Readiness Audit only**. Inspect the actual repository and verify the implementation status of prior missions. Report: (1) existing functionality; (2) prior mission implementation evidence; (3) gaps and root causes; (4) proposed architecture; (5) affected source files and PostgreSQL migrations; (6) canonical blockchain and market validation contracts; (7) PIT and correction methods; (8) reconciliation/reference calculation plan; (9) provenance, lineage and fingerprints; (10) downstream invalidation and governance; (11) testing and independent certification; (12) measurable acceptance criteria; and (13) phased implementation order. **Do not modify code until I explicitly approve the plan.** Keep `execution_enabled=false` and do not sign or broadcast transactions.

---

## Mission 31 acceptance checklist

- [ ] Actual repository data pipelines and prior mission status verified.
- [ ] Canonical history, chain identity and finality independently validated.
- [ ] Missing, duplicate, stale, conflicting and out-of-order observations detected.
- [ ] TAO/Alpha market data checked against applicable protocol arithmetic and precision.
- [ ] Historical subnet identity and lifecycle traceable.
- [ ] Point-in-time availability enforced across analytics and research.
- [ ] Independent reconciliation distinguishes independent from correlated evidence.
- [ ] Corrections preserve original evidence and deterministic reconstruction.
- [ ] Certified datasets have fingerprints, versioned lineage and reproducibility.
- [ ] Independent certification is scoped, authorized, expirable and revocable.
- [ ] Data contamination triggers downstream invalidation and controlled recovery.
- [ ] End-to-end certification preserves BTRS authority, BTPS ledger and `execution_enabled=false`.

## Next mission preview

**Mission 32 — Quantitative Trading Platform Strategy Robustness, Market Microstructure & Execution Simulation Certification.** Evaluate TAO ↔ Alpha strategy simulations under realistic liquidity, slippage, fees, reserve movement, price impact, delays, partial fills, adverse selection and stress scenarios using certified Mission 31 data, without enabling live execution.

**Stop after Phase 01 and await explicit approval.**
