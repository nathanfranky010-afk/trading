# Mission 31 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0202_release_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused. No correction, rewind, replay, or certification was run.

There is no dataset certificate. A neighbor parent match, a unique block hash, and an empty `alpha_price_history` table are not a certified history. The stored block window is incomplete, and 2,459 quarantined data-quality issues remain.

## Inventory

| System | Stored state | What a later data-quality phase can use |
| --- | --- | --- |
| BTIS blocks | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. Spec null = 0. Spec 494 = 0. Parent hashes null = 0. Duplicate hashes = 0. Neighbor parent mismatches = 0. One gap of 5,301 blocks after 9,544,049. That hole is 9,544,050 through 9,549,350. Sources: backfill 10,845, live 414. Block time does not go backward. `inserted_at` is not before `block_time`. State root null = 0. | The unique block number and unique block hash. The neighbor parent join only compares `block_number - 1`, so a healthy parent count does not close the hole. |
| BTIS jobs | Job 109 is the only collection job. It is `paused` at cursor 9,544,050, source archive, kind blocks. Checkpoint `backfill_109` is 9,544,049. `live_blocks` is 9,558,473. | The paused cursor sits on the first missing block. Rewind was not called. |
| BTIS events | Events 2,287,042. Extrinsics 188,632. Event identity inside a stored block is the primary key `(block_number, event_index)`. One runtime-upgrade row goes from spec 491 to spec 492 at block 9,542,322. | Stored events for stored blocks. Events inside the 5,301-block hole are absent. |
| BTIS pools and prices | Pool snapshots 1,452,411. Null spot price, null TAO reserve, and null alpha reserve are 0 on those rows. `alpha_price_history` is 0. `tao_price_history` is 0. `subnet_emissions` is 0. | Integer rao columns on the pool snapshot. No second price source is stored. |
| BTIS subnets | Lifecycles 129: 128 `alpha_amm` and 1 `root`. All 129 have a null `ended_block`. Current subnet rows 129, every `as_of_block` is 9,549,351. Metadata history 903, and every row is also at block 9,549,351. The seven fields are identity, symbol, tempo, mechanism, hyperparameters, owner coldkey, and owner hotkey, 129 rows each. | One snapshot on the first stored block after the hole. It is not a lifecycle series across 9,541,914 through 9,558,473. |
| BTAS | Analytics checkpoints for trades, candles, flows, whales, anomalies, liquidity, market overviews, and subnet analysis are all 9,555,569. That is 2,904 blocks and 576,932 events behind `live_blocks`. Candles 90,112, keyed by bucket time, with no block number. Market transactions 13,220. Liquidity estimates 6: 1 null `price_impact`, 5 zeros. Regimes 0. Correlations 0. Technical indicators 0. Trading features 0. There is no `btas` schema. | Candle basis `spot_state` or `executed_trade`. The feature builder is not on the analytics pass. |
| Quality issues | `data_quality_reports` is 0. `data_quality_issues` is 2,459, all `quarantined`, and none carry `://`. Fee identity 2,203 on market transactions. Missing price 256 on market anomalies, each with a null block number. Market anomalies 370. | The quarantined rows. They are not attached to a report, and this audit did not resolve them. |
| BTSS | 12 strategies, all `RESEARCH`. 12 versions, every `code_hash` is `0`. 1,536 signals, all `UNVALIDATED`, every expiry null. Watermark `btss_registry` is 9,555,569. | The publish watermark. No signal has a certified input fingerprint. |
| BTBS | Runs 80 and 82 are `completed`, with `execution_enabled` false and `result_is_performance` false. Research datasets 0. Certification results 0. Release assurance rows 0. `btbs.governance_versions` is absent. | Deterministic run rows. They are not certified datasets. |
| BTRS / BTPS / BTES | Risk policies and decisions 0. Paper accounts, entries, orders, and fills 0. Execution orders 0. | Empty ledgers. There is no fill price to reconcile and no decision to invalidate. |
| Processes | The research server is running on 127.0.0.1 port 8766. Unsigned `/btbs` returns to sign-in. Live, backfill, analytics, paper, and backtest workers are not running. The unit files under `deployment/systemd/` are not installed. | No collector is closing the hole. |

`app/blockchain` has no genesis-hash check. `PROFILES` and `SUPPORTED_SPECS` are `{491, 492, 493}`. `SPEC_NAME` is `node-subtensor`.

## Verified prior missions

The recorders below exist in code. Their committed research rows are 0 unless this inventory says otherwise. This audit did not recompute them.

| Mission | Verified in code | Data-quality meaning |
| --- | --- | --- |
| 12–15 | `inspect_freshness` counts the missing block window, duplicate hashes, and neighbor parents. The parent check joins only `block_number - 1`. Dataset acceptance and the 289-bucket phrase stay in the existing tests. | A parent status of healthy does not mean the 5,301-block hole is gone. |
| 16 | `certify_chain` records a gap as `FAIL`. Latency stays `NOT_EVALUATED` with evidence `not measured`. | Research certification is not a dataset certificate. Committed certification rows are 0. |
| 17–21 | Operations, portfolio, stress, regime, and orchestration. Holdout stays unsearched and `cross_subnet` stays false when those recorders run. | No research dataset is stored. |
| 22 | Paper release stays `REJECTED` when recomputed. The fingerprint hashes that rejected payload. | A rejected paper release is not a data certificate. |
| 23–25 | Learning, agents, and quality assurance stay fail-closed. Agents grant no tool. Quality benchmarks reject a fabricated fixture. | No agent may certify a dataset. |
| 26 | Telemetry stays `unknown` when recomputed. The chain reading stays `FAIL` while the gap remains. | Missing telemetry is not a healthy source. |
| 27 | Backup stays `unverified`. No dump and no restore. | A reconstruction cannot be certified from a backup that was not taken. |
| 28 | RPC trust stays `FAIL` while the gap remains. Genesis stays unchecked. Assurance stays `not_authorized`. | One collection path is not an independent second source. |
| 29 | Ingestion stays `FAIL`. Feature duration stays empty. No benchmark baseline is stored. | No measured replay duration exists. |
| 30 | Release assurance stays `not_authorized`. The build stays `unverified`. Gates stay `FAIL`. | A platform release reading does not certify market data. |

`app/backtesting/quality.py` is Mission 14 `observe` at `m14-quality-v1`. It requires an accepted dataset and a drift row. Research datasets are 0, so it has nothing to observe. The Mission 31 module must not overwrite that file.

## What the stored history actually guarantees

`stage_block` returns `duplicate` when the same block number and hash are already stored. A different hash at the same number is not rewritten by the archive reader; that path raises. `rewind_above` can delete facts above a kept hash. This audit did not call it.

Historical range insertion compares a new block's parent with the stored neighbor when that neighbor exists. The 5,301-block hole has no neighbor on the far side of the missing span, so the parent check that only looks at `block_number - 1` stays quiet. Duplicate hashes are prevented by the unique `block_hash` constraint, and the measured duplicate count is 0.

Pool snapshots are unique on `(block_number, lifecycle_id)`. Their stored spot, TAO reserve, and alpha reserve are populated. `alpha_price_history` is a separate table whose source is constrained to `swap_runtime`, and it has no rows. `tao_price_history` has no rows and no provider. There is no stored independent price to reconcile against the pool snapshot.

Subnet identity, symbol, tempo, mechanism, hyperparameters, and owner keys are stored once, at block 9,549,351. That block is the first stored block after the hole. Applying that snapshot to blocks before 9,549,351 would be a silent use of later metadata. This audit does not do that.

`app/processing/features.py` builds a view from closes at or before `as_of_block` and labels undefined indicators. `FEATURE_VERSION` is `features-spec491-v1`. The analytics command does not call it. Trading features and technical indicators are 0, so `availability_basis` has no stored row. Candle buckets have a timestamp and no block number.

Fee identity failures are already quarantined: 2,203 issues, status `quarantined`, severity `high`, object type `market_transactions`. Missing prices are 256 quarantined issues with a null block number. Reports that would group those issues are 0. None of these rows were resolved or ignored.

## Missing data-quality capabilities

1. No canonical-history certificate binds chain identity, genesis, finality, and a continuous block range. The measured hole is still the only gap.
2. No genesis hash is checked. `app/blockchain` does not contain that check.
3. Neighbor parent equality is not a continuity proof across a missing span.
4. `alpha_price_history` and `tao_price_history` are empty, so no independent price reconciliation exists. Pool spot prices are not a second source.
5. Subnet metadata is one block, 9,549,351. Registration, end, and metadata change across the stored range are not a series.
6. Point-in-time availability is implemented for a feature view that nothing in the analytics pass calls. Feature rows are 0.
7. Corrections are not versioned events. `rewind_above` deletes later facts. The quarantined issues have no correction row and no report.
8. Dataset fingerprints, lineage, and consumption gates are absent. Strategy `code_hash` values are `0`. Research datasets are 0.
9. No quality score is stored. The 289-bucket phrase remains a research gate, not a market-data certificate.
10. No independent reviewer, expiry, or revocation is stored for a dataset.
11. Downstream invalidation has no paper, risk, or execution row to rewrite, and it must not invent one.
12. `/btbs` has no historical data-quality section. The page ends at Release engineering.

## Root causes

1. Collection stopped at the hole. Job 109 is paused at cursor 9,544,050. Completeness cannot become a pass while that job stays paused, and this mission does not resume it.
2. The parent check was written for stored neighbors. The hole is visible to a block-number span check and invisible to the neighbor join.
3. Runtime spot prices were stored on pool snapshots. The dedicated `swap_runtime` price table was never filled, and no fiat provider row was stored.
4. Subnet metadata was written at the first block after the hole. Later phases must not treat block 9,549,351 as the identity of every earlier block.
5. Fee mismatches were quarantined instead of repaired. Resolving them would change historical classification, which is a correction and is not approved here.
6. Features, indicators, regimes, and correlations were left unwired or empty. There is no feature lineage to certify.
7. Missions 16–30 store fail-closed research readings. They do not certify market data, and their empty committed rows are the current evidence.
8. `execution_enabled` is hard-false. A data repair that opens an account, signs, or rewrites a paper fill would break that boundary.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after `ReleaseAssurance` and revision `0202_release_assurance`. The module is `app/backtesting/historical_integrity.py`. `app/backtesting/quality.py` stays the Mission 14 observer. The new module records facts it can read and leaves every fingerprint, reviewer, expiry, price repair, and quality score null. It does not call `rewind_above`, `stage_block`, `collect`, `run_pipeline`, `feature_view`, `open_account`, `certify_*`, or `record_release_assurance`. It does not import `bittensor`. It does not call `session.execute`. `execution_enabled` stays false. Evidence text must not contain `://` or a credential. The 2,459 quarantined issues stay quarantined.

```text
record_data_contract → record_canonical_history → record_market_integrity
        → record_subnet_identity → record_temporal_integrity → record_reconciliation
        → record_correction → record_lineage → record_quality_metrics
        → record_dataset_certification → record_invalidation
        → page → record_corruption → record_data_assurance
```

The page reader stops before the corruption row and the assurance row. A second call returns the existing row. A blank operator is refused. A paper account or a `VALIDATED` strategy is refused. The words `VERIFIED` and `CERTIFIED` are not stored. A neighbor parent count of 0, a duplicate hash count of 0, and a monotonic block time do not become a certificate.

Trust stays split. The research database is the only scope. The recording operator is not a reviewer. `certified` stays false. Quarantine of an existing issue is not changed to resolved. Chain access stays read-only. BTRS is not given a new decision. Paper rows are not rewritten.

## Data contracts

Contract, `m31-contract-v1`, state `uncontracted`. No quality policy, threshold, or dataset fingerprint is stored. Scope is `research database`.

Canonical history, `m31-chain-v1`, state `FAIL`. The recorder stores the measured gap, the paused job, duplicate hashes 0, neighbor mismatches 0, parent nulls 0, and `genesis_checked` false. The state stays `FAIL` while the gap is positive.

Market integrity, `m31-market-v1`, state `NOT_EVALUATED`. Pool null counts, `alpha_price_history` 0, `tao_price_history` 0, fee-identity issues 2,203, and missing-price issues 256 are stored. No price is fabricated and no fee is repaired.

Subnet identity, `m31-subnet-v1`, state `NOT_EVALUATED`. The recorder stores 129 lifecycles, all open, and metadata confined to block 9,549,351. It does not copy that snapshot backward.

Temporal integrity, `m31-temporal-v1`, state `NOT_EVALUATED`. Time reversals and inserts before block time are stored from the measurement. Feature rows stay 0. Availability basis stays unused. No lookahead pass is declared.

Reconciliation, `m31-reconciliation-v1`, state `unverified`. Provider count stays 0. A single collection path is not independent evidence. No tolerance and no agreement flag are invented.

Correction, `m31-correction-v1`, state `not_authorized`. `correction_written` stays false. `rewind_called` stays false. Original issues stay quarantined.

Lineage, `m31-lineage-v1`, state `NOT_EVALUATED`. Feature rows, indicator rows, research datasets, and non-zero code hashes stay 0. No fingerprint is stored.

Quality metrics, `m31-metrics-v1`, state `FAIL`. Missing blocks and quarantined issues are cited. No numeric score is stored.

Dataset certification, `m31-certification-v1`, state `not_authorized`. It runs only after metrics are `FAIL`. `certified` stays false. Reviewer count stays 0. Expiry stays null. Evidence must not contain `CERTIFIED`.

Invalidation, `m31-invalidation-v1`, state `not_authorized`. Paper accounts stay 0. Signals stay `UNVALIDATED`. No historical paper row is rewritten because none exists.

Corruption test, `m31-corruption-v1`, state `not_run`. The signing scan must be clear. No row is deleted, no hash is conflicting by injection, and no gap is filled. A clear scan is not a corruption test.

Assurance, `m31-assurance-v1`, state `not_authorized`. Scope stays `research database`. `certified` and `authorizes_live` stay false. Evidence says this reading does not certify the dataset and does not authorize live trading.

## Proposed phases

Phase 02 records the contract at `m31-contract-v1` in `btbs.data_contracts`, revision `0203_data_contracts`. State `uncontracted`.

Phase 03 records canonical history at `m31-chain-v1` in `btbs.data_chain_checks`, revision `0204_data_chain_checks`. State `FAIL`. The job is not resumed.

Phase 04 records market integrity at `m31-market-v1` in `btbs.data_market_checks`, revision `0205_data_market_checks`. State `NOT_EVALUATED`. No price is written.

Phase 05 records subnet identity at `m31-subnet-v1` in `btbs.data_subnet_checks`, revision `0206_data_subnet_checks`. State `NOT_EVALUATED`.

Phase 06 records temporal integrity at `m31-temporal-v1` in `btbs.data_temporal_checks`, revision `0207_data_temporal_checks`. State `NOT_EVALUATED`.

Phase 07 records reconciliation at `m31-reconciliation-v1` in `btbs.data_reconciliations`, revision `0208_data_reconciliations`. State `unverified`.

Phase 08 records corrections at `m31-correction-v1` in `btbs.data_corrections`, revision `0209_data_corrections`. State `not_authorized`. `rewind_above` is not called.

Phase 09 records lineage at `m31-lineage-v1` in `btbs.data_lineage`, revision `0210_data_lineage`. State `NOT_EVALUATED`.

Phase 10 records quality metrics at `m31-metrics-v1` in `btbs.data_quality_metrics`, revision `0211_data_quality_metrics`. State `FAIL`. No score is stored.

Phase 11 records dataset certification at `m31-certification-v1` in `btbs.data_certifications`, revision `0212_data_certifications`. State `not_authorized`.

Phase 12 records invalidation at `m31-invalidation-v1` in `btbs.data_invalidations`, revision `0213_data_invalidations`. State `not_authorized`.

Phase 13 adds a read-only Historical data section on `/btbs` after Release engineering. An empty section says `No stored historical data.` A stored section shows `uncontracted`, `FAIL`, `NOT_EVALUATED`, `unverified`, and `not_authorized`. POST stays 405. The section does not show the corruption reading or the assurance reading. The research server is restarted only so that section can load.

Phase 14 records the corruption test at `m31-corruption-v1` in `btbs.data_corruptions`, revision `0214_data_corruptions`. State `not_run`.

Phase 15 records assurance at `m31-assurance-v1` in `btbs.data_assurance`, revision `0215_data_assurance`, only after the page test has run. State `not_authorized`. Acceptance then runs the Mission 31 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, and rolls back. Schema tests that expect revision `0005` stay unchanged. `tests/test_mission13_page.py` is not rewritten. `tests/test_service_recovery.py` is not run. Older alembic assertions in the Mission 13 through 31 tests are repinned to the final head. Job 109 is left paused. The 2,459 quarantined issues are left in place.

## Affected files

Phase 02 adds `app/backtesting/historical_integrity.py`, the contract model in `app/database/models/btbs.py`, and revision `0203_data_contracts`. Later phases add the chain, market, subnet, temporal, reconciliation, correction, lineage, metrics, certification, invalidation, corruption, and assurance models on `ResearchTables`. The simulations page and `app/api/btbs_read.py` gain one read-only section. Grants stay writer DML, reader SELECT, and writer sequence. Downgrade refuses when rows exist.

These files are not rewritten: `app/collectors/`, `app/collectors/blocks/store.py`, `app/monitoring/freshness.py`, `app/analytics/pipeline.py`, `app/processing/features.py`, `app/processing/apply.py`, `app/backtesting/quality.py`, `app/backtesting/dataset.py`, `app/backtesting/runner.py`, `app/risk/`, `app/paper/`, `app/execution/`, and `app/blockchain/`. No issue row is updated. No block is inserted.

## Validation, reconciliation, and point-in-time methods

Canonical history is the measured block span, the one gap, the hash uniqueness, and the neighbor parent count. Finality is not re-read from an endpoint. Genesis stays unchecked. The chain row fails while `gap_blocks` is positive.

Market validation cites stored null counts and the quarantined fee-identity and missing-price issues. It does not recompute a spot price, a fee, or a reserve identity. `docs/MARKET_CALCULATIONS.md` remains the formula reference. A missing `alpha_price_history` row stays missing.

Subnet validation cites the single metadata block. It does not project block 9,549,351 onto earlier blocks.

Temporal validation cites monotonic stored block times and the empty feature table. Event time is `block_time`. Processing time is `inserted_at` on the block. Availability time has no feature row. A decision-time check is not declared.

Reconciliation has no second provider. The row stays `unverified`. Correlated calls from the same collection path are not recorded as independent proof.

Corrections stay unauthorized. Original pool rows, events, and quarantined issues remain. Replay is not run.

## Lineage, invalidation, and certification

Lineage stays unevaluated while features, datasets, and real code hashes are absent. Certification cannot be issued from a `FAIL` metrics row. The certification row stores `not_authorized` and `certified` false. Invalidation does not rewrite signals or paper rows. Assurance does not certify the dataset and does not authorize live trading.

## Safeguards

`execution_enabled` stays false on every new row. The writer grant on `auth.users` is not changed. New tables stay off `BtbsBase`, so revision `0005` does not create them. Evidence does not contain an endpoint or a secret. Job 109 stays paused. Spec 494 stays unsupported. The 289-bucket phrase, the holdout seal, and `cross_subnet=false` stay as they are. Quarantined issues stay quarantined.

## Acceptance criteria

- The contract stays `uncontracted`. Canonical history and quality metrics stay `FAIL`. Market, subnet, temporal, and lineage stay `NOT_EVALUATED`. Reconciliation stays `unverified`. Correction, certification, invalidation, and assurance stay `not_authorized`. The corruption test stays `not_run`.
- `certified` and `authorizes_live` stay false. No fingerprint, reviewer, expiry, repaired price, or quality score is invented.
- The measured gap remains 5,301 blocks after 9,544,049. Job 109 stays paused at cursor 9,544,050. Duplicate hashes stay 0. The 2,459 quarantined issues stay 2,459.
- Strategy statuses stay `RESEARCH`. Paper accounts stay 0. `execution_enabled` stays false.
- The new page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405. The section does not show `VERIFIED` or `CERTIFIED`.
- Committed Mission 31 rows are 0 after the tests. No production database is migrated and no destructive test is run.

## Open questions

1. Closing the 5,301-block hole is collection work. Mission 31 does not resume job 109.
2. A genesis hash can be checked only after one is supplied. This plan does not invent one.
3. Filling `alpha_price_history` or `tao_price_history` would be a new collection. The empty tables stay empty.
4. Resolving the 2,203 fee-identity issues would change historical trades. That correction is not approved.
5. A numeric quality score is not proposed. Metrics stay `FAIL` while the hole and the quarantined issues remain.

Mission 32 is not started.
