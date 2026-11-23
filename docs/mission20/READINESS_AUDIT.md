# Mission 20 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0068_stress_promotions`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

## Inventory

| System | Stored state | What regime research can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,451, 493 = 9,064. One gap of 5,637 blocks after 9,543,713. Job 109 is `paused` at cursor 9,543,714. One runtime upgrade, 491 to 492. No upgrade row reaches spec 493. Blocks 9,549,410–9,549,412 are labeled 493. | The stored blocks. The chain is not continuous. |
| BTAS | Candle, flow, trade, liquidity, anomaly, overview, subnet, and whale checkpoints are 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. There is no `analytics_regimes`, `analytics_correlations`, or `analytics_scores` checkpoint. `market_regimes` is 0. `subnet_correlations` is 0. Distinct 5-minute candle buckets are 247. Closed 5-minute buckets through the candle checkpoint are 317, and the regime lookback requires 289. Six quotes: five stored price impacts are 0 and one is empty. | Candles and quotes through the checkpoint. The documented classifier has not been applied. |
| BTSS | Twelve strategies, all `RESEARCH`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. Code hashes are `0`. | The stored decisions. No validated strategy. |
| BTBS | Runs 80 and 82, nets 0 and −19,248,739 rao. Folds, datasets, portfolios, and committed stress rows are 0. | The two runs. No accepted research dataset. |
| BTRS | 0 policies and 0 decisions. `r` and `d` are unset. A buy still rejects on a missing regime. | The fail-closed decision path. No stored approval. |
| BTPS | 0 accounts and 0 journal entries. | No equity path and no regime-conditioned return. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run order. |

`btbs.governance_versions` is absent. Mission 15 is the audit only. Mission 16’s decision remains `FAIL`. Mission 19’s tail risk, scenarios, contagion, and validation stay empty when recomputed, and those rows are not left committed.

## Missions 12–19

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Datasets and walk-forward. A window with a block gap is rejected. `cross_subnet` stays false. A request that includes `market_regimes` while that table is empty is `regimes_absent`. | Datasets and folds are 0. |
| 13 | A cash book and six allocation methods. Equal weight is the only method that can be `applied`. Covariance is `unavailable`. | No book is stored. |
| 14 | Drawdown, volatility, and drift from a paper journal. Fewer than 2 closed trades is `INSUFFICIENT_DATA`. Quality leaves the regime label empty. | The journal is empty. |
| 15 | The governance audit only. | No approval table. `reactivate` raises `approval`. |
| 16 | Certification through `decide`. | Certification rows are empty. The decision is `FAIL`. |
| 17 | Operational review, failed renewal, and refused promotion. | Those committed rows are empty. |
| 18 | A rejected portfolio window, unavailable covariance, and an unobserved stress reading. Closed buckets are 317 against a required 289, and correlation rows are 0. | Those committed rows are empty. |
| 19 | A rejected stress window, unevaluated VaR and Expected Shortfall, unobserved scenarios, unapplied liquidity, unavailable contagion, insufficient drawdown, untransitioned protection, a refused BTRS/BTPS link, unvalidated coverage, unevaluated recovery, and a refused promotion. | Those committed rows are empty. Recomputing them stays fail-closed. |

## Existing regime machinery

`app/analytics/correlation.py` `classify` is `btas-regime-v2`. The first matching rule wins. The labels stored by `btis.market_regimes` are `bullish`, `bearish`, `sideways`, `high_volatility`, and `uncertain`. The trend statistic is the documented `t = G / (sigma * sqrt(k))`, with `t_trend` 2.0 and `t_flat` 1.0. High volatility is a current sigma at least 2.0 times a baseline of 7 earlier windows. Coverage below 0.9, an inactive price, a stale spot, or an ambiguous trend is `uncertain`. Confidence stays empty. There is no hidden Markov model, no clustering library, and no scikit-learn import in `app/`.

`app/strategy/regime.py` consumes supplied labels and does not classify prices. Its names are `bullish`, `bearish`, `range_bound`, `high_volatility`, `low_liquidity`, and `unknown`. `uncertain` maps to `unknown`. `sideways` is not `range_bound`. `app/risk/decision.py` accepts `bullish`, `bearish`, `sideways`, `high_volatility`, and `uncertain`.

## Root causes

1. The research chain still has one gap, so a regime dataset from the first stored block through the analytics checkpoint is rejected.
2. The regime, correlation, and score passes have no checkpoint. The classifier exists, and the closed-bucket count meets 289, and `market_regimes` is still 0. Distinct candle buckets, 247, are a different count from the 317 closed buckets.
3. Three label lists are already stored in code. A new taxonomy would invent names the tables and the risk gate do not accept.
4. There is no paper equity path and no closed paper trade. Run 82 is one simulation loss, not a return by regime. Strategy suitability has no sample.
5. Correlation rows are 0. Contagion, covariance, and a correlation-instability regime have no stored pairs. Pearson and Spearman stay empty below the documented floors.
6. No forecast horizon, calibration target, or confidence level is stored. An in-sample label is not a forecast. Choosing a horizon and emitting `P(R[t+h] = k | F[t])` would be an invented probability.
7. Mission 15 was not built. An adaptation cannot be authorized. `reactivate` stays refused. `r` and `d` are unset, so BTRS does not approve a larger exposure.
8. Job 109 is paused on the archive budget. Filling the gap is a separate data repair. This mission does not restart that job.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0068_stress_promotions`. `execution_enabled` stays false. No signer is added. Production is not migrated. Job 109 is not restarted and not killed. The analytics collector is not started. `classify` thresholds are not changed. No scikit-learn, hidden Markov, or clustering model is added. `open_account` is not called. No strategy becomes `VALIDATED`. Run 82 is not copied into a regime return. No horizon, probability, or confidence is invented. BTRS is not bypassed.

Phase 02 records one regime dataset request at `m20-dataset-v1`. The window from block 9,541,914 through the analytics checkpoint 9,555,569 is rejected as `range_not_stored`. The stored gap is 5,637 blocks. No price, reserve, regime label, or return is filled. The fingerprint records the rejection. A second call returns the same row.

Phase 03 records the existing taxonomy at `m20-taxonomy-v1` as `not_applied`. The labels are the five names already allowed on `market_regimes`. The rules are mutually exclusive because the first match wins. Liquidity deterioration, correlation instability, and a systemic TAO shock are not stored labels. `uncertain` is the insufficient-data state. No new label is added.

Phase 04 records classification as `not_applied`. The rule baseline is the existing `classify` function, and it has 0 stored rows. Clustering and a hidden Markov model stay unspecified. Confidence stays empty. A second call returns the same row.

Phase 05 records transitions as `not_observed`. With 0 regime rows there is no change point, no transition probability, and no false-alarm count. No hysteresis length is chosen. A second call returns the same row.

Phase 06 records the forecast as `NOT_EVALUATED`. No horizon is stored. The probability stays empty. The reading states that an in-sample label is not forecast skill. A second call returns the same row.

Phase 07 records suitability as `INSUFFICIENT_DATA`. The paper journal has 0 entries. Net P&L, drawdown, and volatility stay empty. Run 82 is not a return by regime. A second call returns the same row.

Phase 08 records predictive risk as `NOT_EVALUATED`. Stored VaR rows are 0. Conditional volatility, liquidity-deterioration probability, and correlation stress stay empty. The reading does not authorize a BTRS bypass. A second call returns the same row.

Phase 09 records adaptation as `refused`. `btbs.governance_versions` is absent. `reactivate` raises `approval`. No exposure is increased and no strategy becomes `VALIDATED`. A second call returns the same row.

Phase 10 records walk-forward validation as `not_scored`. No accepted dataset is stored. The holdout is not searched. `cross_subnet` stays false. A second call returns the same row.

Phase 11 records the champion comparison as `not_compared`. Paper accounts are 0. No challenger is promoted and no account is opened. A second call returns the same row.

Phase 12 records the model lifecycle as `not_registered`. The strategy code hash remains `0`. No model is retrained and no replacement is activated. A second call returns the same row.

Phase 13 adds a read-only Regime section on `/btbs`. An empty section says `No stored regime.` A stored section shows the rejected dataset, `not_applied`, `not_observed`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `refused`, `not_scored`, `not_compared`, and `not_registered`. POST stays 405. The research server is restarted only so that section can load.

Phase 14 records certification compatibility as the existing Mission 16 `FAIL`. Governance stays absent. No requirement is flipped to `PASS`. `execution_enabled` stays false. A second call returns the same row.

Phase 15 runs the Mission 20 tests with the Mission 16 decision tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/regime_intelligence.py` and `btbs.regime_datasets` as the next revision after `0068_stress_promotions`. Later phases add taxonomy, classification, transition, forecast, suitability, predictive-risk, adaptation, walk-forward, comparison, lifecycle, and certification rows on `ResearchTables`. The simulations page gains a read-only section. `app/analytics/correlation.py`, `app/risk/decision.py`, and `app/strategy/regime.py` are not rewritten. `app/paper/account.py` is not wrapped.

## Statistical methods

- Dataset acceptance stays the Mission 12 rule. A gap rejects the window. Missing prices, labels, and returns are not filled.
- Regime classification, when a row is stored, stays `btas-regime-v2`: `t = G / (sigma * sqrt(k))`, coverage 0.9, 24 active returns, trend 2.0, flat 1.0, and a volatility ratio of 2.0 against 7 baseline windows. This audit does not run that pass.
- Pearson and Spearman stay empty below `max(30, ceil(0.8 * n_expected))` pairs, below `ceil(0.2 * n_expected)` non-zero returns, or on zero variance. No shrinkage and no tail dependence are added.
- VaR and Expected Shortfall stay empty. There is no loss sample and no stored confidence level. The formulas already recorded in Mission 19 are not computed.
- Drawdown on an empty ledger stays empty. Run 82 is not a regime-conditioned loss.
- Fee identity remains `gross_input_rao * fee_rate // 65535`. A stored price impact of 0 is not an exit cost.
- A forecast probability is not emitted. No horizon, seed, calibration bin, or scoring rule is chosen in this audit.

## Point-in-time and leakage

The dataset ceiling remains the analytics checkpoint. A feature after that checkpoint is `beyond_checkpoint`. The gap inside the window is `range_not_stored`. A regime label, when one exists, is an as-of label from information available at that bucket. A future label is not written back onto an earlier decision. The final holdout is not searched. In-sample agreement with `classify` is not stored as forecast skill.

## Governance and BTRS

`decide` stays the Mission 16 rule. The current blockers remain the chain gap, the missing spec-493 upgrade, the three mislabeled blocks, the rejected buy, the absent governance table, the conditional recovery, the analytics lag, and the unopened paper experiment. An adaptation request calls `reactivate` and requires the `approval` refusal. It does not call `promote` or `open_account`. A predictive row cannot raise `r` or `d`. `execution_enabled` stays false.

## Acceptance criteria for the proposed phases

- The window 9,541,914 through 9,555,569 is rejected, the gap is 5,637, and the fingerprint repeats.
- The taxonomy names only the five stored regime labels, and confidence stays empty.
- Classification, transition, forecast, suitability, and predictive risk stay empty while the sample is empty.
- Adaptation is refused, strategy statuses stay `RESEARCH`, and no paper account is opened.
- Walk-forward stays unscored, the comparison stays unopened, and no model is activated.
- The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.
- The Mission 16 decision remains `FAIL`. Job 109 stays paused at cursor 9,543,714. The gap stays 5,637 blocks.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 20 tests, the eleven Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still raises `rejected dataset` and is not rewritten.

Mission 21 is not started.
