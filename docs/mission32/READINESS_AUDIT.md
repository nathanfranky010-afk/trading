# Mission 32 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0215_data_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No runtime quote was requested. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused. No backtest, paper account, risk decision, or swap was run.

Mission 31 did not certify the dataset. A stored pool spot, a stored fee rate of 33, and six liquidity quotes are not an execution model. A stored `price_impact` of 0 is not `quote.tao_slippage / Q`.

## Inventory

| System | Stored state | What a later simulation phase can use |
| --- | --- | --- |
| BTIS blocks | 11,259 blocks, 9,541,914 through 9,558,473. One gap of 5,301 blocks after 9,544,049. Spec 494 count is 0. Job 109 is paused at cursor 9,544,050. | The stored window only. The hole stays missing. |
| BTIS pools | 1,452,411 pool snapshots. Null spot, null TAO reserve, null alpha reserve, and null `fee_rate` are 0. Every stored `fee_rate` is 33. | Integer reserves, spot, and the stored fee rate. They are not a second price source and not a fee certificate. |
| BTIS prices | `alpha_price_history` is 0. `tao_price_history` is 0. | No independent price to compare with a quote. |
| BTIS trades | Market transactions 13,220: `alpha_sell` 7,158, `alpha_buy` 3,379, `stake_transfer` 1,673, `root_stake_add` 716, `root_stake_remove` 294. | Observed stake events. Output comes from the event, not from a local curve. |
| Quality | 2,459 quarantined issues: `fee_identity` 2,203 and `missing_price` 256. | The fee mismatches stay quarantined. This audit did not repair them. |
| BTAS quotes | `liquidity_estimates` is 6, model `btas-liquidity-v1`, none stale. Five `tao_to_alpha` rows have `slippage_rao` 0 and `price_impact` 0, at blocks 9,555,406 and 9,555,569, sizes 1, 10, 100, and 1,000 TAO. One `alpha_to_tao` row at block 9,555,556 has non-zero slippage and a null `price_impact`. Output and fee are populated on all six. | Three quote blocks. A zero impact is stored, and it is not treated as a verified impact. |
| BTAS other | Regimes 0. Trading features 0. Correlations were not recounted. | No regime series and no feature availability row. |
| BTSS | 12 strategies, all `RESEARCH`. 1,536 signals, all `UNVALIDATED`. | No validated strategy and no certified signal. |
| BTBS | Runs 80 and 82 are `completed`, `execution_enabled` false, `result_is_performance` false. Research datasets 0. Certification results 0. Data certifications 0. Data assurance 0. | Two research runs. They are not an execution-aware certificate. |
| BTRS / BTPS / BTES | Risk policies 0. Risk decisions 0. Paper accounts, orders, fills, and entries 0. Execution orders 0. | Empty ledgers. There is no fill to reconcile. |
| Mission 31 | Head `0215_data_assurance`. Historical-data rows 0. Recomputing the chain stays `uncontracted`, `FAIL`, `NOT_EVALUATED`, `unverified`, `not_authorized`, and `not_run`. Certified stays false. | A fail-closed data reading. It is not a certified historical input. |

`PROFILES` and `SUPPORTED_SPECS` are `{491, 492, 493}`. `app/blockchain/market.py` is the only module that names `sim_swap_tao_for_alpha` and `sim_swap_alpha_for_tao`. `certification.py` refuses `sim_swap` anywhere else under the scanned packages.

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Mission | Verified in code | Simulation meaning |
| --- | --- | --- |
| 12–15 | Freshness counts the hole. Dataset acceptance and the 289-bucket phrase stay in the existing tests. | A freshness pass does not price a swap. |
| 16 | `certify_chain` stays `FAIL` while the gap remains. `certify_latency` stays `NOT_EVALUATED` with evidence `not measured`. | Latency is not a stored distribution. |
| 17–21 | Operations through orchestration stay fail-closed. `describe` in `robustness.py` reshuffles a supplied sample. It uses `DRAWS = 32` and `SEED = 0` only when called. | That reshuffle is not a pool simulation and was not run here. |
| 22 | Paper release stays `REJECTED` when recomputed. | A rejected paper release is not a fill contract. |
| 23–25 | Learning, agents, and quality assurance stay fail-closed. | No agent may certify an execution model. |
| 26–30 | Telemetry, recovery, security, performance, and release stay fail-closed. Release assurance does not authorize deployment. | A platform reading is not a swap certificate. |
| 31 | `historical_integrity.py` records the hole, the empty price histories, the single metadata block, and the 2,459 quarantined issues. Assurance stays `not_authorized`. | Historical inputs for a replay are not certified. |

`app/backtesting/quality.py` remains Mission 14 `observe`. `app/backtesting/robustness.py` remains the sample reshuffle. `app/backtesting/execution/spec491.py` and `runtime_quote.py` remain the existing settlement code. Mission 32 must not overwrite them.

## What the current execution path actually does

`Spec491StakeModel.settle` checks the fee identity `(gross_input_rao * fee_rate) // 65535` and then uses the observed event output. The class docstring says the model does not compute a swap output from reserves. A missing observed output is `rejected` with `no_observed_output`. Root is rejected as `root_not_amm`. Specs other than 491 are rejected as `unsupported_spec`.

`settle_quote` in `runtime_quote.py` fills only when a stored `liquidity_estimates` row matches lifecycle, block, direction, and size. A missing row is `no_quote`. Specs outside `{491, 492, 493}` are `unsupported_spec`. The output and fee are the stored runtime integers. `UnconfiguredExecutionModel.simulate` rejects with `no_model_configured`.

`docs/MARKET_CALCULATIONS.md` records the published constant-weight relation and says the local closed form is not executed as the stored quote. `app/analytics/liquidity.py` says the same. `price_impact` is `quote.tao_slippage / Q` only when the runtime returned slippage and the size is not zero. A thin reserve stores impact as NULL. This audit found five stored zeros and one NULL. It does not recompute an impact.

`app/backtesting/runner.py` walks decision points and calls `settle_quote`. When `stored_quotes_only` is false, a missing quote stops the walk so the worker can fetch. `app/workers/backtest.py` can pass a runtime fetcher. That fetch is a read of `sim_swap_*` through `app/blockchain/market.py`. This audit did not call it. The two completed runs are stored with `execution_enabled` false and `result_is_performance` false. They are not rerun.

`app/paper/signal.py` posts a fill only from a stored quote output. `open_account` still does not require a research approval. This audit did not call it. Paper tables are 0.

`app/risk/decision.py` returns `execution_enabled` false. A required quote with null slippage is `missing_impact`. A requested size above the stored TAO reserve is `insufficient_liquidity` when reserve enforcement is on. No risk policy is stored, so no capacity decision exists. Mission 32 must not insert one and must not override `evaluate`.

Partial execution is not modeled. A quote either fills the requested size or rejects. This audit does not add a partial-fill rule.

## Missing simulation capabilities

1. No market-state contract binds a dataset fingerprint, a model version, a seed, and a risk-policy version. Data certification is absent and the data assurance row is absent.
2. No independent swap reference is stored. The local balancer equation is documented and not executed. Six quotes cover three blocks.
3. Deterministic pool impact is not separated from uncertain slippage. Five impacts are 0 and one is NULL. The non-zero slippage row has no stored impact.
4. Fee rate 33 is stored on every pool snapshot, and 2,203 event rows still fail the fee identity. No gross/net certificate exists.
5. Signal time, quote time, hypothetical submission, and hypothetical inclusion are not stored. Latency evidence remains `not measured`. No seed for an inclusion draw is stored.
6. No point-in-time replay is certified. The hole, the empty feature table, and the uncertified dataset remain.
7. The two completed backtests are not an execution-aware comparison. `result_is_performance` is false.
8. Paper accounting has no account, order, fill, or entry to reconcile.
9. Regime, walk-forward, and parameter-sensitivity results for execution are absent. `describe` was not called.
10. Liquidity capacity is not bound to a stored BTRS policy. Policies and decisions are 0.
11. No independent reviewer, expiry, or revocation is stored for an execution model. Self-certification is not available.
12. `/btbs` has no execution-simulation section. The page ends at Historical data.

## Root causes

1. The stored quote path was built to keep the runtime integer. A local curve was intentionally not the stored price. Six rows do not cover the pool history.
2. Impact was written as zero when runtime slippage was zero, and left NULL on the one row with non-zero slippage. Zero is not a certified impact.
3. Fee mismatches were quarantined. A snapshot `fee_rate` of 33 does not repair those events.
4. Latency was left unevaluated in Mission 16. No inclusion evidence was collected.
5. Mission 31 left the dataset uncertified because of the hole, the empty price histories, and the quarantined issues. A replay cannot upgrade that reading.
6. Paper and risk tables were left empty. Opening an account or inserting a policy would create a ledger this mission has not approved.
7. The completed runs are research rows with execution disabled. Calling the runtime fetcher again is not a certification step.

## Proposed architecture

New module `app/backtesting/execution_simulation.py`. It records measurements. It does not call `sim_swap`, does not execute the local curve, does not fetch quotes, does not start a backtest, does not open a paper account, and does not call `evaluate` or `describe`.

`app/backtesting/quality.py`, `robustness.py`, `runner.py`, `execution/spec491.py`, `execution/runtime_quote.py`, `analytics/liquidity.py`, `blockchain/market.py`, `paper/`, and `risk/` stay as they are.

Chain:

`record_simulation_contract` → `record_swap_reading` → `record_impact_reading` → `record_fee_reading` → `record_latency_reading` → `record_replay_reading` → `record_backtest_execution` → `record_paper_consistency` → `record_robustness_reading` → `record_capacity_reading` → `record_model_certification` → page → `record_execution_stress` → `record_execution_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `simulation`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. Amounts stay integers. NULL stays NULL. A stored impact of 0 is counted as zero, not rewritten as a ratio.

Stored states, and the words that must not be stored as success: `UNTESTED`, `TESTING`, `VALIDATED`, `CERTIFIED`, `INSUFFICIENT_DATA`, `MODEL_UNCERTAIN`, `FAILED`, `EXPIRED`, `REVOKED`. The stored states are the fail-closed ones below.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m32-contract-v1` | `uncontracted` | `btbs.simulation_contracts` | `0216_simulation_contracts` |
| 03 | `m32-swap-v1` | `NOT_EVALUATED` | `btbs.simulation_swaps` | `0217_simulation_swaps` |
| 04 | `m32-impact-v1` | `FAIL` | `btbs.simulation_impacts` | `0218_simulation_impacts` |
| 05 | `m32-fee-v1` | `FAIL` | `btbs.simulation_fees` | `0219_simulation_fees` |
| 06 | `m32-latency-v1` | `NOT_EVALUATED` | `btbs.simulation_latencies` | `0220_simulation_latencies` |
| 07 | `m32-replay-v1` | `FAIL` | `btbs.simulation_replays` | `0221_simulation_replays` |
| 08 | `m32-backtest-v1` | `NOT_EVALUATED` | `btbs.simulation_backtests` | `0222_simulation_backtests` |
| 09 | `m32-paper-v1` | `not_authorized` | `btbs.simulation_paper` | `0223_simulation_paper` |
| 10 | `m32-robustness-v1` | `NOT_EVALUATED` | `btbs.simulation_robustness` | `0224_simulation_robustness` |
| 11 | `m32-capacity-v1` | `not_authorized` | `btbs.simulation_capacity` | `0225_simulation_capacity` |
| 12 | `m32-certification-v1` | `not_authorized` | `btbs.simulation_certifications` | `0226_simulation_certifications` |
| 13 | page | read-only | none | none |
| 14 | `m32-stress-v1` | `not_run` | `btbs.simulation_stress` | `0227_simulation_stress` |
| 15 | `m32-assurance-v1` | `not_authorized` | `btbs.simulation_assurance` | `0228_simulation_assurance` |

`0228_simulation_assurance` revises `0227_simulation_stress`. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores scope `research database`, with policy version, fingerprint, seed, and assumption empty.

Phase 03 stores quote rows 6, distinct quote blocks 3, `local_curve_executed` false, and `reserves_priced` false. Evidence says the six quotes do not certify a swap model.

Phase 04 stores zero impacts 5, null impacts 1, and nonzero impacts 0. State stays `FAIL` while nonzero impacts are 0. The zero rows are not rewritten.

Phase 05 stores snapshot fee-rate nulls 0, the observed rate 33, and quarantined `fee_identity` issues 2,203. State stays `FAIL` while that issue count is positive. No event is reclassified.

Phase 06 stores latency NULL, inclusion rows 0, and seed NULL. Evidence is `not measured`.

Phase 07 stores the measured gap and certified false. State stays `FAIL` while `gap_blocks` is positive. The gap size is measured, not hardcoded in the check. The test asserts 9,544,049 and 5,301. No replay is executed.

Phase 08 stores completed runs 2, both with `execution_enabled` false and `result_is_performance` false. No new run is claimed.

Phase 09 stores paper accounts 0. `open_account` is not called.

Phase 10 stores regimes 0 and draws run 0. `describe` is not called. The code constants in `robustness.py` are not copied in as a result.

Phase 11 stores risk policies 0 and risk decisions 0. It does not call `evaluate`.

Phase 12 runs only after impact and replay are `FAIL`. Certified stays false. Reviewer count is 0. Expiry stays empty. Evidence says this reading does not certify a strategy, and it must not contain `CERTIFIED`.

Phase 13 adds a read-only Execution simulation section on `/btbs` after Historical data. Empty text is `No stored execution simulation.` The reader stops at the certification row. The section shows `uncontracted`, `FAIL`, `NOT_EVALUATED`, and `not_authorized`. It does not show `CERTIFIED`, `VALIDATED`, `TESTING`, `not_run`, or `m32-assurance`. POST `/btbs` stays 405. The research server is restarted only so the new section can load. Unsigned `/btbs` still returns to sign-in.

Phase 14 calls `signing_offenders()` and stores `not_run`. No quote row is inserted, deleted, or changed. A clear scan is not an execution stress test.

Phase 15 stores `not_authorized` through `record_execution_assurance`. Certified stays false. `authorizes_live` stays false. Scope is `research database`. Evidence says this reading does not certify a strategy and does not authorize live trading. The page test runs before this migration exists.

## Pricing and pool-state method

The swap reading counts stored quotes and records that reserve-based output was not computed. Pool spot, TAO reserve, and alpha reserve stay on the existing snapshot rows. No new spot is written to `alpha_price_history`. The published balancer equation stays documentation. Comparison with an independent reference is recorded as not done.

## Cost, slippage, and latency plan

Fee phase counts the stored rate and the quarantined mismatches. It does not invent a fee and does not apply a haircut. Impact phase counts zero, null, and nonzero impacts separately and does not divide slippage by size again. Latency phase stores NULL. No delay distribution and no inclusion seed are invented.

## Replay and point-in-time safeguards

Replay stays `FAIL` while the measured hole remains and the dataset is uncertified. The recorder does not walk signals, does not call `feature_view`, and does not read a block after the decision block. Feature rows stay 0.

## BTBS and BTPS

The backtest reading counts the two completed runs and does not call `run_backtest` or `simulate`. The paper reading counts empty tables and does not call `open_account`, `post_buy`, or `post_sell`. Historical paper rows stay absent, so none are rewritten.

## BTRS and governance

The capacity reading counts policies and decisions. It does not insert a policy, does not call `evaluate`, and does not change a permitted size. `execution_enabled` on any new row is false. A `VALIDATED` strategy or an existing paper account blocks the recorder.

## Robustness and capacity

No regime row, no walk-forward execution, and no parameter grid are created. Capacity stays `not_authorized` because BTRS has no stored policy to apply. A favorable baseline is not stored.

## Independent certification

Certification requires the impact and replay readings to be `FAIL`, then stores `not_authorized`. Reviewer count stays 0. There is no developer or agent signature. Assurance does not authorize live trading. Stress is `not_run` and is not a certificate.

## Affected files

- `app/backtesting/execution_simulation.py`
- `app/database/models/btbs.py`, appended after `DataAssurance`
- `migrations/versions/0216_simulation_contracts.py` through `0228_simulation_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission32_*.py`
- `docs/mission32/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–32, excluding tests that still expect `0005_btbs_schema`

Not changed: collectors, `market.py`, `liquidity.py`, `runner.py`, `spec491.py`, `runtime_quote.py`, `robustness.py`, `quality.py`, `historical_integrity.py`, paper, risk, execution, and deployment units.

## Acceptance criteria

- Head on `btis_test` is `0228_simulation_assurance` after the last test upgrades.
- The new simulation tables are 0 after rollback.
- Paper accounts, risk policies, risk decisions, and `VALIDATED` strategies stay 0.
- Liquidity estimates stay 6. Their `price_impact` values stay five zeros and one NULL.
- Quarantined issues stay 2,459. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049. Spec 494 stays 0.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`.
- The page section is `Execution simulation`. Empty text is `No stored execution simulation.` POST `/btbs` stays 405.
- Acceptance runs the Mission 32 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No `sim_swap` call, no `open_account`, no `run_backtest`, no `evaluate`, and no broadcast.

## Open questions

1. A later mission could request read-only runtime quotes for sizes that are not stored. This mission does not. Six quotes remain the measured set.
2. The one quote with non-zero slippage and a null impact is not backfilled. Filling `slippage / size` would invent the impact this audit refuses.
3. Snapshot `fee_rate` 33 and 2,203 quarantined fee identities disagree. The events stay quarantined.
4. `open_account` remains ungated. This mission does not wrap it.
5. Mission 33 is not started.
