# Mission 34 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0241_construction_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No drift test was run. No strategy was suspended. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused.

There is no monitoring baseline. Mission 31 did not certify the dataset. Mission 32 did not certify an execution model. Mission 33 did not certify a portfolio. An empty paper journal is not observed performance. A stored `price_impact` of 0 is not execution-cost drift. A statistical warning is not stored, because no sample exists to test.

## Inventory

| System | Stored state | What a later monitoring phase can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. One gap of 5,301 blocks after 9,544,049. Job 109 is paused at cursor 9,544,050. Quarantined issues 2,459. `system_health` has 142 rows. Operational incidents 0. | The hole and the paused job. Process samples are not a strategy baseline. |
| BTAS | Correlations 0. Regimes 0. Features 0. Liquidity estimates 6: five impacts are 0 and one is NULL. | No dependency series and no verified impact. |
| BTSS | 12 strategies, all `RESEARCH`. 1,536 signals, all `UNVALIDATED`. | No validated strategy and no certified signal. |
| BTBS monitor | Monitoring baselines, evaluations, drift, quality, and actions are 0. Strategy health is 0. Research datasets are 0. | `detect` refuses a dataset that is not accepted. There is no accepted dataset. |
| BTBS portfolio | Portfolio versions 0. Construction assurance rows 0. Data certifications 0. Simulation certifications 0. Runs 80 and 82 remain completed research runs with `result_is_performance` false. | No target weight and no certified book. |
| BTRS / BTPS | Risk policies 0. Risk decisions 0. Paper accounts 0. Paper entries 0. | No budget and no journal. |

`MIN_CLOSED_TRADES` in `app/backtesting/baseline.py` is 2. `drift.py` stores `INSUFFICIENT_DATA` when closed trades are below that floor, and it lists CUSUM as `unavailable` because no CUSUM formula is documented. `strategy_health.record_health` stores the same floor from an empty journal and leaves Sharpe, drawdown, volatility, and CUSUM empty. `alerts.raise_alerts` refuses a missing accepted dataset and does not alert on an insufficient drift sample. `health.check` does not call `incidents.record`.

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Mission | Verified in code | Monitoring meaning |
| --- | --- | --- |
| 12–14 | Freshness counts the hole. `detect` and `observe` require an accepted dataset. Drift below two closed trades stays `INSUFFICIENT_DATA`. | No baseline and no drift row exist. |
| 15–17 | Strategy health stays `INSUFFICIENT_DATA` on an empty journal. Alerts do not open from that sample. `cross_subnet` stays false where those recorders run. | Run 82 is not drift. |
| 18–23 | Covariance, optimization, regime, and paper release stay fail-closed. | No correlation baseline and no paper account. |
| 24–25 | Agents grant no tool. Quality assurance stays fail-closed. | An agent cannot approve a monitor. |
| 26 | Telemetry stays `unknown` when recomputed. The cause reading stays `hypothesized`, with confirmed cause and confidence empty. | A hypothesis is not a confirmed cause. |
| 27–30 | Recovery, security, performance, and release stay fail-closed. | A platform reading is not a monitoring certificate. |
| 31 | Historical assurance stays `not_authorized`. | Data freshness is not a certified baseline. |
| 32 | Execution impact stays `FAIL`. Assurance stays `not_authorized`. | Six quotes are not a certified cost model. |
| 33 | Eligibility stays `ineligible`. The budget stays `infeasible`. Assurance stays `not_authorized` and does not activate a portfolio. | There is no target allocation to drift from. |

`app/backtesting/drift.py`, `strategy_health.py`, `alerts.py`, `observability.py`, `portfolio_construction.py`, and `app/monitoring/` stay as they are. Mission 34 must not overwrite them.

## What current monitoring actually does

`detect` reads evaluations joined to baselines for one accepted dataset. With no dataset, it cannot run. The methods it would store are rolling comparison, CUSUM, drawdown, cost-adjusted, bootstrap, and trade distribution. Only CUSUM is marked unavailable for lack of a formula. The others stay `INSUFFICIENT_DATA` below two closed trades. This audit did not call `detect`.

`record_health` counts paper entries. The count is 0. It calls `measure(())` and `describe(())`, which return empty performance figures, then stores those empties. It does not read run 82 as drift. Strategy health rows are 0 because this function was not committed.

`inspect_freshness` and `health.evaluate` compare heartbeats, checkpoint stalls, and a 10-block lag alert. Those constants are operational. They are not a strategy-return threshold and not a portfolio-drift threshold. Missing telemetry stays an alert input. It is not treated as healthy.

`incidents.record` can store a draft. Operational incidents are 0. Health checking does not call it. This audit did not call it.

The page already has a Monitor section. Its empty text is `No stored monitor.` Portfolio construction is the last research section.

## Missing monitoring capabilities

1. No monitoring contract binds a baseline version, a window, a threshold, or a fingerprint. Monitoring baselines are 0.
2. No strategy degradation sample exists. Closed trades are below the existing floor of 2 because the journal is empty. CUSUM remains undocumented.
3. No target weight and no observed virtual weight exist. Portfolio books and paper entries are 0. The half-sum drift measure has no inputs.
4. Correlation rows are 0. No diversification baseline and no shrinkage are stored.
5. Liquidity drift has the same six quotes Mission 32 failed: five zero impacts and one null impact, plus 2,203 quarantined fee identities. Latency stays unmeasured.
6. Feature rows are 0. Regimes are 0. All 1,536 signals are `UNVALIDATED`. No input distribution is stored.
7. Research-to-paper attribution has two completed runs that are not performance claims and a paper journal of 0. No cause is supported.
8. No change-point, p-value, false-positive rate, or confidence is stored. A warning cannot be calibrated on an empty sample.
9. No BTRS policy exists to authorize a restriction. Strategies stay `RESEARCH`. None is suspended by a monitor.
10. No reallocation proposal, reviewer, or human approval is stored. No weight change is pending.
11. No independent monitoring certificate, expiry, or revocation is stored.
12. `/btbs` has no allocation-monitoring section. The page ends at Portfolio construction.

## Root causes

1. Dataset acceptance never ran, so `detect`, `observe`, and `raise_alerts` have no accepted dataset.
2. The paper journal was left empty. Health and drift both refuse to treat that emptiness as a performance change.
3. Mission 33 left the portfolio uncertified and stored no book. There is no target weight to compare.
4. Correlation, regime, and feature tables were left empty. A drift statistic would be an invented series.
5. Mission 32 left execution impact failed. A zero impact is not a change in cost.
6. CUSUM was explicitly left unavailable. This mission does not document a new formula.
7. Operational health and strategy monitoring are separate. A heartbeat sample does not become a baseline.
8. Agents were left without a tool and without certification authority.

## Proposed architecture

New module `app/backtesting/allocation_monitoring.py`. It records measurements. It does not call `detect`, `record_health`, `raise_alerts`, `incidents.record`, `construct`, `evaluate`, or `describe`. It does not suspend a strategy, write a weight, or invent a threshold, a p-value, a CUSUM, or a drift score.

Chain:

`record_adaptive_contract` → `record_degradation_reading` → `record_allocation_drift` → `record_correlation_drift` → `record_cost_drift` → `record_signal_drift` → `record_paper_gap` → `record_change_reading` → `record_restriction_reading` → `record_reallocation_proposal` → `record_monitoring_certificate` → page → `record_adaptive_stress` → `record_adaptive_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `adaptive`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. NULL stays NULL. The half-sum drift measure is not computed.

The spec words `HEALTHY`, `WATCH`, `DEGRADED`, `CRITICAL`, `RESOLVED`, and `RECERTIFICATION_REQUIRED` are not stored. `INSUFFICIENT_DATA` is stored where the sample is empty, because that is the existing drift status and it is not a failure proof.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m34-contract-v1` | `uncontracted` | `btbs.adaptive_contracts` | `0242_adaptive_contracts` |
| 03 | `m34-degradation-v1` | `INSUFFICIENT_DATA` | `btbs.adaptive_degradation` | `0243_adaptive_degradation` |
| 04 | `m34-allocation-v1` | `INSUFFICIENT_DATA` | `btbs.adaptive_allocation` | `0244_adaptive_allocation` |
| 05 | `m34-correlation-v1` | `NOT_EVALUATED` | `btbs.adaptive_correlation` | `0245_adaptive_correlation` |
| 06 | `m34-liquidity-v1` | `FAIL` | `btbs.adaptive_liquidity` | `0246_adaptive_liquidity` |
| 07 | `m34-signal-v1` | `NOT_EVALUATED` | `btbs.adaptive_signals` | `0247_adaptive_signals` |
| 08 | `m34-attribution-v1` | `NOT_EVALUATED` | `btbs.adaptive_attribution` | `0248_adaptive_attribution` |
| 09 | `m34-change-v1` | `INSUFFICIENT_DATA` | `btbs.adaptive_changes` | `0249_adaptive_changes` |
| 10 | `m34-restriction-v1` | `not_authorized` | `btbs.adaptive_restrictions` | `0250_adaptive_restrictions` |
| 11 | `m34-reallocation-v1` | `not_authorized` | `btbs.adaptive_reallocations` | `0251_adaptive_reallocations` |
| 12 | `m34-certification-v1` | `not_authorized` | `btbs.adaptive_certifications` | `0252_adaptive_certifications` |
| 13 | page | read-only | none | none |
| 14 | `m34-stress-v1` | `not_run` | `btbs.adaptive_stress` | `0253_adaptive_stress` |
| 15 | `m34-assurance-v1` | `not_authorized` | `btbs.adaptive_assurance` | `0254_adaptive_assurance` |

`0254_adaptive_assurance` revises `0253_adaptive_stress`. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores scope `research database`. Baseline identity, window, threshold, and fingerprint stay empty.

Phase 03 stores journal entries 0, closed trades 0, and the existing floor `MIN_CLOSED_TRADES` of 2. Sharpe, drawdown, and CUSUM stay NULL. State stays `INSUFFICIENT_DATA`. `record_health` is not called.

Phase 04 stores portfolio books 0 and paper entries 0. Allocation drift stays NULL. State stays `INSUFFICIENT_DATA`. No weight is written.

Phase 05 stores correlation rows 0 and shrinkage NULL. State stays `NOT_EVALUATED`. Pearson is not called.

Phase 06 stores quote rows 6, zero impacts 5, null impacts 1, and fee-identity issues 2,203. Latency stays NULL. State stays `FAIL` while nonzero impacts are 0. The quote rows are not rewritten.

Phase 07 stores feature rows 0, regime rows 0, and 1,536 `UNVALIDATED` signals. State stays `NOT_EVALUATED`.

Phase 08 stores completed runs 2, paper entries 0, and confirmed cause NULL. State stays `NOT_EVALUATED`. The two runs are not treated as expected performance.

Phase 09 stores closed trades 0, CUSUM NULL, and confidence NULL. State stays `INSUFFICIENT_DATA`. No change point is invented.

Phase 10 stores risk policies 0 and risk decisions 0. `restriction_applied` stays false. State stays `not_authorized`. No strategy status is changed.

Phase 11 stores `proposal_written` false, `approved` false, and reviewer count 0. State stays `not_authorized`. No weight is proposed as a number.

Phase 12 runs only after degradation is `INSUFFICIENT_DATA` and liquidity is `FAIL`. Certified stays false. Reviewer count is 0. Expiry stays empty. Evidence says this reading does not certify a monitor, and it must not contain `CERTIFIED`.

Phase 13 adds a read-only Allocation monitoring section on `/btbs` after Portfolio construction. Empty text is `No stored allocation monitoring.` The reader stops at the certification row. The section shows `uncontracted`, `INSUFFICIENT_DATA`, `NOT_EVALUATED`, `FAIL`, and `not_authorized`. It does not show `HEALTHY`, `WATCH`, `DEGRADED`, `CRITICAL`, `CERTIFIED`, `not_run`, or `m34-assurance`. The existing text `No stored monitor.` stays. POST `/btbs` stays 405. The research server is restarted only so the new section can load.

Phase 14 calls `signing_offenders()` and stores `not_run`. No quote, signal, or strategy status is changed. A clear scan is not a drift test.

Phase 15 stores `not_authorized` through `record_adaptive_assurance`. Certified stays false. `authorizes_live` stays false. `activates_strategy` stays false. Scope is `research database`. Evidence says this reading does not certify a monitor and does not authorize live trading. The page test runs before this migration exists.

## Baselines and statistics

The contract stores no window and no threshold. Degradation records the existing closed-trade floor and the empty journal. It does not calibrate a new false-positive rate. Change detection leaves CUSUM and confidence empty. A short sample is `INSUFFICIENT_DATA`, not `DEGRADED`.

## Allocation, correlation, and liquidity

Allocation drift stays NULL while books and paper entries are 0. Correlation drift is `NOT_EVALUATED` while correlation rows are 0. Liquidity drift repeats the failed quote counts and does not divide slippage by size.

## Research-to-paper attribution

The attribution reading counts the two completed runs and the empty journal. Confirmed cause stays NULL. A difference is not named as a market change, a model error, or an operational failure.

## BTRS and restrictions

The restriction reading counts policies and decisions. Both are 0. It does not suspend a strategy, does not call `evaluate`, and does not mark a certificate revoked. Fail-closed here means no automated restriction is applied, because no policy authorizes one.

## Proposals

The reallocation reading stores no current weight and no proposed weight. `approved` stays false. Generating the row does not move capital. Human approval is absent, so the state stays `not_authorized`.

## Independent certification

Certification requires the insufficient degradation reading and the failed liquidity reading, then stores `not_authorized`. Reviewer count stays 0. An agent does not sign it. Assurance does not activate a strategy and does not authorize live trading. Stress is `not_run`.

## Affected files

- `app/backtesting/allocation_monitoring.py`
- `app/database/models/btbs.py`, appended after `ConstructionAssurance`
- `migrations/versions/0242_adaptive_contracts.py` through `0254_adaptive_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission34_*.py`
- `docs/mission34/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–34, excluding tests that still expect `0005_btbs_schema`

Not changed: `drift.py`, `strategy_health.py`, `alerts.py`, `observability.py`, `portfolio_construction.py`, `execution_simulation.py`, `historical_integrity.py`, `app/monitoring/`, paper, risk, collectors, and deployment units.

## Acceptance criteria

- Head on `btis_test` is `0254_adaptive_assurance` after the last test upgrades.
- The new adaptive tables are 0 after rollback.
- Monitoring baselines, strategy health, portfolio books, paper entries, risk policies, and `VALIDATED` strategies stay 0.
- Signals stay 1,536 `UNVALIDATED`. Strategies stay 12 `RESEARCH`.
- Liquidity estimates stay 6. Their impacts stay five zeros and one NULL.
- Quarantined issues stay 2,459. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`.
- The page section is `Allocation monitoring`. Empty text is `No stored allocation monitoring.` `No stored monitor.` remains. POST `/btbs` stays 405.
- Acceptance runs the Mission 34 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No `detect`, no `record_health`, no `raise_alerts`, no `incidents.record`, and no broadcast.

## Open questions

1. The closed-trade floor of 2 is an existing constant. This mission records it and does not calibrate a new degradation threshold.
2. The half-sum allocation measure is not computed. Both weight vectors are absent.
3. CUSUM stays unavailable. No formula is added.
4. `health.check` still does not record incidents. This mission does not hook it.
5. Mission 35 is not started.
