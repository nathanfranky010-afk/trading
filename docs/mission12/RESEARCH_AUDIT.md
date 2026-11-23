# Mission 12 Phase 01 audit

Read on 2026-11-22 from `btis_test`, revision `0019_operational_incidents`. No implementation file was changed. `execution_enabled` stays false. The chain was not called. Production was not migrated. The collector stays stopped.

`docs/btss/RESEARCH_METHODOLOGY.md` and `docs/btbs/HISTORICAL_COVERAGE.md` still describe the production warehouse of 208 spec-491 blocks. That warehouse is not this research database. The counts below are the research database.

## Existing functionality

| System | What exists | What a research run can use today |
| --- | --- | --- |
| BTIS | 9,123 contiguous blocks, 9,549,351–9,558,473. Spec 492 × 59, spec 493 × 9,064. Pool snapshots cover the same span, and none of them has a null spot or a null fee rate. 13,220 market transactions end at 9,555,569. | Raw blocks and pool state through the stored head. Trades stop at the analytics checkpoint. |
| BTAS | Spot candles: 63,232 five-minute, 20,736 fifteen-minute, 5,120 one-hour, 1,024 four-hour. Distinct five-minute buckets: 247, from 2026-11-20 12:35 through 2026-11-21 09:10 America/New_York. Capital-flow rows: 45,056 over the same bucket span. Six runtime quotes, model `btas-liquidity-v1`. | Candles and flows through the analytics checkpoint. Regimes, correlations, opportunity scores, `trading_features`, `technical_indicators`, `alpha_price_history`, and `tao_price_history` have 0 rows. |
| BTSS | Twelve strategies, all status `RESEARCH`. Registry refuses `VALIDATED`. One pass stored 1,536 signals at block 9,555,569, all `UNVALIDATED`, all with a null expiry, and none with execution enabled. Actions: BUY 128, HOLD 128, NO_SIGNAL 359, BLOCKED 921. | The stored decisions. A null expiry stops BTRS before a buy. |
| BTBS | `metrics.measure`, `optimize.search`, `walk`, `compare`, `montecarlo.resample`, and `robustness.describe` are implemented and tested on supplied rows. The runner simulates `buy_and_hold` from stored quotes. Runs 80 and 82 completed on blocks 9,555,400–9,555,569, spec 493, `execution_enabled` false, `result_is_performance` false. Run 80 stored 0 fills. Run 82 stored 2 fills, net P&L −19,248,739 rao, and warning `sharpe_not_computed`. | Those two runs. Fold and trial tables have 0 rows. The runner does not call `walk` or `search`. |
| BTRS | `evaluate` returns APPROVE, REDUCE, or REJECT with execution disabled. Budget is `floor(equity * r / d)` only when both caps are set. A missing expiry, regime, correlation, or quote rejects. | 0 policies and 0 decisions. |
| BTPS | Ledger replay and a sticky stop exist. The paper command refuses a database name that does not end in `_test`. | 0 accounts and 0 fills. |
| BTES | Unsigned dry-run machine. A halt stays halted. Live execution is not implemented. | 0 orders. |

The twelve stored rules and their signal counts at the one decision block:

| Strategy | Stored result |
| --- | --- |
| `hold_tao` | HOLD 128 |
| `buy_and_hold` | BUY 128 |
| `momentum` | BLOCKED 128 |
| `mean_reversion` | BLOCKED 128 |
| `breakout` | BLOCKED 79, NO_SIGNAL 49 |
| `capital_flow` | BLOCKED 74, NO_SIGNAL 54 |
| `whale` | NO_SIGNAL 128 |
| `liquidity` | No stored signal. Its empty config is rejected, so `research_registry` leaves it out. |
| `rotation` | BLOCKED 128 |
| `relative_value` | BLOCKED 128 |
| `regime` | NO_SIGNAL 128 |
| `fusion` | BLOCKED 128 |
| `machine_learning` | BLOCKED 128. `enabled: true` raises because the data gate is closed. |

## Coverage and checkpoints

`live_blocks` is 9,558,473, written 2026-11-22 02:18 America/New_York. The block time of that head is 2026-11-21 19:02:24 America/New_York. Every analytics checkpoint and the strategy watermark `btss_registry` are 9,555,569. The gap to the stored head is 2,904 blocks. The window inside the checkpoints has no block gap.

Regime, correlation, and score jobs still require 289 closed five-minute buckets. The warehouse has 247 distinct five-minute buckets, so those three tables stay empty. That is the same shortfall named in the stored health errors.

Quotes exist at 9,555,406 (10 TAO, TAO to alpha), 9,555,556 (one alpha-to-TAO size), and 9,555,569 (1, 10, 100, and 1,000 TAO, TAO to alpha). A simulation fill uses one of those stored runtime integers. A missing quote rejects.

## Root causes

- Walk-forward, parameter search, comparison, and resampling are library functions. Nothing writes `backtest_validation_folds` or `backtest_optimization_trials`, and the runner does not call them.
- The research window ends at the analytics checkpoint. Blocks 9,555,570–9,558,473 have pool snapshots and no trades, candles, flows, or signals.
- 247 five-minute buckets are short of the 289-bucket regime requirement, so a regime-dependent rule has no stored label.
- Momentum’s EMA is computed inside `app/strategy/momentum.py` from closes and flow. All 128 momentum decisions are BLOCKED, so the stored pass did not have the inputs that rule requires. BTAS still stores EMA, RSI, MACD, Bollinger, and ATR as unspecified.
- Six quotes cannot support a cross-subnet cost-aware test. Run 80 completed with zero fills for that reason.
- Every stored signal is `UNVALIDATED` and has no expiry. BTRS refuses that buy. No policy row sets `r` or `d`.
- `btbs.risk_free_per_period` is unset, so Sharpe and Sortino stay empty. That is the current formula, which refuses to treat the rate as zero.
- Paper promotion has no approval table. Empty paper and dry-run tables are the current state.
- The machine-learning gate still names the old 208-block span. The gate stays closed. The span text is stale, and the strategy stays disabled.

## Proposed architecture

Stay on `btis_test`. Add a research dataset record that names the block bounds, the checkpoint it respects, the feature tables it includes, and a checksum of those keys. A period that crosses 9,555,569, or that asks for a regime row when none is stored, is rejected. No row is fabricated to fill the 42-bucket shortfall.

Point the existing strategy classes at that dataset. Versions stay `RESEARCH`. `VALIDATED` stays outside the registry. The first hypotheses are the rules already written: `hold_tao`, `buy_and_hold`, `momentum`, and `mean_reversion`. Mean reversion remains blocked while the regime table is empty. The machine-learning strategy stays disabled.

Call `optimize.search` on training rows only and store each trial in `backtest_optimization_trials`. Call `walk` for expanding and rolling folds, purge a label that reaches the test segment, and store the frozen parameters and test P&L in `backtest_validation_folds`. The final holdout stays behind `TrainView.holdout`, which already raises `HoldoutSealed`.

Score with `metrics.measure`. Leave Sharpe and Sortino empty until a risk-free rate is approved. Resamples use `montecarlo.resample` and keep its note that a reshuffle drops pool dependence. `compare` lines up strategies that share the same window, capital, fee source, and quote model. A missing quote stays a rejection.

The simulations page reads those stored fold and trial rows. An empty table stays empty. A later paper promotion writes an operator approval and then a BTPS account. It does not set `execution_enabled`, and it does not create a BTES broadcast.

## Affected files

Phase 02 would add a dataset model and one migration after `0019_operational_incidents`, plus a read-only builder beside `app/backtesting/warehouse.py`. Phases 03–05 would call `app/strategy/registry.py`, `app/backtesting/optimize.py`, and `app/backtesting/walk.py` from the runner in `app/backtesting/runner.py`, and write the fold and trial tables that already exist in `app/database/models/btbs.py`. Phase 06 reuses `app/backtesting/metrics.py`, `app/backtesting/montecarlo.py`, and `app/backtesting/robustness.py`. Phase 07 reuses `app/backtesting/compare.py` and `app/strategy/baselines.py`. Phase 08 extends `app/api/btbs_page.py` and `app/api/btbs_read.py`. Phase 09 adds an approval record read by `app/workers/paper.py`. No change to `app/blockchain/` signing paths. Production is not in the migration target.

## Mathematical methods

Reuse the formulas already in `docs/MARKET_CALCULATIONS.md` and the modules above.

- Fee: `gross_input_rao * fee_rate // 65535`. A null stored fee stays null.
- Execution price and spot candles stay the documented integer definitions. Moving price is not spot.
- Momentum EMA uses smoothing `2/(length+1)`, seeded by the first SMA. Defaults are 12 and 26, with a 24-bar return and a volume ratio above 1.5.
- Mean-reversion z uses the sample deviation of the previous closes and excludes the current bar. Defaults are lookback 30, entry −2, exit −0.25, invalidate −3, and the label `range_bound`.
- Simple return is the change divided by the previous equity. Volatility divides by `n − 1`. Sharpe and Sortino are per decision and require `risk_free_per_period`. They are not annualized. Annualized return stays empty when the span is shorter than `blocks_per_year` or the rate is unset.
- Maximum drawdown is peak equity minus the later trough, in rao. Profit factor is gross wins over absolute gross losses, empty when there is no loss. Total return on run 82 is −0.00019248739.
- Walk-forward removes a training row whose block or label end reaches the test segment. Search scores rows at or before the training end. Equal scores keep the earlier trial.
- A reshuffle is a description of the supplied trades. It is not a forecast.

## Look-ahead and overfitting safeguards

- Dataset bounds stop at the analytics checkpoint that existed when the dataset was built.
- `require_past` rejects a training row that reaches the test segment. Validation and embargo rows stay out of the selector.
- `TrainView.holdout` raises during selection. `holdout_score` stays empty.
- The search result warns that its scores came from the training window. The same seed repeats a random draw. The budget stops the search.
- A fold’s test P&L is computed from the parameters the selector returned for that fold.
- Signals already carry one `as_of_block`. A candle bucket that ends after the decision is not an input.
- `result_is_performance` stays false. A completed run is not a profit claim.
- The registry cannot assign `VALIDATED`. Paper promotion requires a stored operator approval. Live execution stays unimplemented.

## Acceptance criteria

1. A dataset row names its block bounds, checkpoint, and checksum, and a second build with the same inputs returns the same checksum.
2. A requested period past 9,555,569, or a requested regime row while that table is empty, is rejected.
3. A training read cannot see the holdout. A label that overlaps the test segment is purged.
4. A search writes one trial row per attempt, stops at its budget, and repeats when the seed repeats. The selected score is the training score.
5. Each walk-forward fold stores its bounds, purged blocks, frozen parameters, and test P&L. Test segments do not share a block.
6. Fills use stored quote integers. A missing quote is a rejection. The fee identity is the integer division above.
7. Sharpe and Sortino stay empty while `btbs.risk_free_per_period` is unset. The resample note stays with the reshuffle.
8. Comparison refuses two runs that differ in window, capital, or execution model.
9. The simulations page shows stored fold and trial rows and leaves an empty run empty.
10. Paper promotion without a stored approval writes no account. `execution_enabled` stays false on every new row.

## Testing strategy

Extend the existing fixture tests in `tests/test_btbs_optimize.py`, `tests/test_btbs_walk.py`, `tests/test_btbs_metrics.py`, and `tests/test_btbs_e2e.py`. Database tests use `btis_test`, roll back, and do not open a chain socket. They do not set `VALIDATED`. They do not start the collector. A dataset checksum test reads the stored candles and checkpoints. A leakage test asks the selector for the holdout and expects `HoldoutSealed`. A promotion test expects no paper account when the approval row is absent.

## Recommended sequence

- Phase 02. Dataset records from the stored checkpoint window. Reject a period the warehouse cannot support. No fabricated feature.
- Phase 03. Bind the existing research rules to that dataset. Keep the machine-learning gate closed. Leave every status `RESEARCH`.
- Phase 04. Persist bounded training-only searches.
- Phase 05. Persist walk-forward folds with purging and a sealed holdout.
- Phase 06. Record the metrics and resamples the current functions already return. Set no risk-free rate in this phase.
- Phase 07. Compare `hold_tao`, `buy_and_hold`, and any other rule whose inputs are stored, on one window and one quote model.
- Phase 08. Show the stored experiment on the simulations page.
- Phase 09. Add the operator approval required before a BTPS account. No live order.
- Phase 10. Run the leakage, checksum, isolation, and promotion tests.

The 289-bucket requirement stays. Collecting the missing blocks, installing a unit, and assigning `VALIDATED` are separate approvals. Mission 13 is not started.
