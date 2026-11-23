# Mission 18 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0046_operational_reports`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left running. The research server on 127.0.0.1:8766 was left running.

## Inventory

| System | Stored state | What a portfolio can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914 through 9,558,473. Specs 491, 492, and 493. One gap of 5,637 blocks after 9,543,713. One runtime upgrade, 491 to 492. No upgrade reaches spec 493. Job 109 is `paused` at cursor 9,543,714. | The stored blocks. The chain is not continuous. |
| BTAS | Analytics checkpoints are 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. 247 distinct five-minute buckets. Regimes 0. Correlations 0. Six quotes, each with a fee. Five stored `price_impact` values are 0 and one is empty. | Candles and quotes through the checkpoint. No correlation matrix. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, each code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. | The stored decisions. The code hash is not a digest. |
| BTBS | Runs 80 and 82, both `buy_and_hold`, nets 0 and −19,248,739 rao. Folds 0. Research datasets, approvals, candidates, portfolios, weights, allocation methods, experiments, baselines, and certification rows are 0. | The two runs. No frozen out-of-sample P&L and no portfolio book. |
| BTRS | 0 policies and 0 decisions. `risk_budget` and `stop_distance` are unset. | The fail-closed decision path. No stored approval. |
| BTPS | 0 accounts and 0 journal entries. | No virtual portfolio and no ledger to reconcile. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run order. |

`btbs.governance_versions` is absent. Mission 15 is the audit only. Mission 17 records exist as code and roll back to empty tables. Recomputing the Mission 16 decision is `FAIL`, and live execution is not authorized.

## Missions 12–17

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Datasets, hypotheses, walk-forward, search, and `review` / `promote`. `cross_subnet` stays false. A window that includes a block gap is rejected. | Datasets and approvals are 0. A request from the new minimum block through 9,555,569 is rejected. |
| 13 | Candidates, a cash book, integer rotation shares, and six allocation methods. Equal weight is the only method that can be `applied`, and only when it matches the stored book. Covariance is constrained to `unavailable`. Liquidity is constrained to `not_applied`. | Those tables are empty. No book is stored. |
| 14 | Baseline, performance, drift, quality, and lifecycle. Fewer than 2 closed paper trades is `INSUFFICIENT_DATA`. CUSUM is unavailable. | Monitor tables are empty. The journal has 0 entries. |
| 15 | `docs/mission15/READINESS_AUDIT.md` only. | No governance implementation. `open_account` does not read an approval. |
| 16 | Certification through `decide`. | The committed certification tables are empty. The recomputed decision is `FAIL`. |
| 17 | Operational review, failed renewal, insufficient health, blocked research, `not_compared`, refused promotion, unavailable rollback, unmeasured latency, and an unsent report. | Those committed tables are empty. The readings, when recomputed, stay fail-closed. |

## Root causes

1. The research chain still has one gap, so no accepted portfolio dataset can start at block 9,541,914 and end at the analytics checkpoint.
2. Analytics were not advanced. There are 247 five-minute buckets, short of the 289-bucket regime gate, and no correlation row. A covariance cannot be estimated from stored correlations.
3. No strategy has a stored out-of-sample P&L, a fold, or a per-subnet result. Run 82 is one simulation loss, not a portfolio return series.
4. The paper journal, the risk policy, and the dry-run order book are empty. There is no virtual capital position to optimize, rebalance, or stress.
5. No numerical solver is imported. Mean-variance, robust covariance, volatility-adjusted, risk-budget, and liquidity-constrained allocation are stored only as `unavailable`. The candidate objective in the Mission 18 specification has no documented `λ`, no documented expected-return estimator, and no documented shrinkage estimator.
6. Five quote `price_impact` values are stored as 0. The documented impact is `quote.tao_slippage / Q`. A stored 0 is not that check. The local constant-weight equation is documented and is not executed as a fill.
7. Mission 15 was not built. A superior backtest cannot be promoted, and there is no approved allocation policy to activate or roll back.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0046_operational_reports`. `execution_enabled` stays false. No signer is added. Production is not migrated. Job 109 is not restarted. `open_account` is not called. No strategy becomes `VALIDATED`. Run 82 is not copied into a return. No risk-free rate, `λ`, shrinkage constant, or subnet weight is invented. Missing returns stay empty.

Phase 02 records one portfolio dataset request at `m18-dataset-v1`. The window from the stored minimum block through the analytics checkpoint is rejected because of the gap. No return is filled. The fingerprint records the rejection. A second call returns the same row.

Phase 03 records covariance as `unavailable`. Correlation rows are 0. The 289-bucket gate is unmet. No shrinkage estimate and no matrix condition number are invented. A second call returns the same row.

Phase 04 records capital efficiency as `INSUFFICIENT_DATA`. Paper accounts are 0, so utilization, reserve, turnover, and drawdown contribution stay empty. Run 82 is not a marginal contribution.

Phase 05 records the six existing allocation methods as `unavailable`. There is no stored book, so equal weight is not applied. No solver is called. The holdout is not scored. `λ` stays empty.

Phase 06 records liquidity as `not_applied`. The six quotes keep the fee identity. Stored `price_impact` of 0 is not treated as a measured impact. No local balancer fill is executed. Capacity stays empty.

Phase 07 records a risk budget as `refused`. `r` and `d` are unset. The allocator does not call a path that bypasses BTRS, and it writes no `APPROVE` decision.

Phase 08 records rebalance as `unavailable`. There is no prior weight and no paper position. Turnover stays empty. No trade is created.

Phase 09 records stress as `not_observed`. No historical scenario row is invented, and no synthetic path is labeled as a chain event.

Phase 10 records out-of-sample validation as `not_scored`. Folds are 0. `cross_subnet` stays false. The holdout is not searched.

Phase 11 records a BTPS portfolio experiment as `not_opened`. No account is created. Balances stay empty.

Phase 12 adds a read-only Portfolio intelligence section on `/btbs`. An empty section says `No stored portfolio intelligence.` A stored section shows the rejected dataset, `unavailable` covariance, `INSUFFICIENT_DATA`, the unavailable methods, `not_applied` liquidity, the refused budget, the unavailable rebalance, `not_observed` stress, `not_scored` validation, and `not_opened`. POST stays 405.

Phase 13 records allocation-policy promotion as `refused`. `btbs.governance_versions` is absent. No policy is activated. Reactivation stays refused.

Phase 14 runs the Mission 18 tests with the Mission 16 decision test and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. The gapped dataset window is not accepted.

## Affected files

Phase 02 adds `app/backtesting/portfolio_intelligence.py` and `btbs.portfolio_datasets` as the next revision after `0046_operational_reports`. Later phases add covariance, efficiency, optimization, liquidity, risk-budget, rebalance, stress, validation, experiment, and promotion rows on `ResearchTables`. The simulations page gains a read-only section. `app/backtesting/allocation.py` is not changed so that equal weight remains the only method that can be `applied` on a Mission 13 book. `app/paper/account.py` is not wrapped. No solver package is added.

## Mathematical and numerical methods

- Dataset acceptance stays the Mission 12 rule: a gap rejects the window. Missing returns are not filled.
- Correlation stays the documented Pearson and Spearman gates: `max(30, ceil(0.8 * n_expected))` pairs, `ceil(0.2 * n_expected)` non-zero returns, and zero variance stays empty. Those gates are unmet.
- Regime history stays 289 closed five-minute buckets. 247 are stored.
- Covariance stays `unavailable` while no qualifying correlation row exists. No shrinkage estimator is added.
- Equal weight, when a later accepted book exists, stays `floor(10000 / (n + 1))` basis points for each selected name and the remainder in cash. This phase has no selected name.
- Fee identity remains `gross_input_rao * fee_rate // 65535`.
- Documented price impact is `quote.tao_slippage / Q`. A stored 0 is not substituted for that quotient. The constant-weight closed form is not executed as a fill.
- Empty performance stays the `measure(())` result: net P&L, drawdown, volatility, Sharpe, Sortino, fees, and turnover empty. Sharpe stays empty while `btbs.risk_free_per_period` is null.
- The candidate mean-variance objective is not computed. `λ` is not set.

## Risk and liquidity constraints

- BTRS still rejects a buy that lacks a signal, a supported spec, an expiry, a size, equity, cash, a quote, or a configured `r` and `d`. None of those inputs are invented.
- Spot age stays 5 blocks. Correlation observations stay at least 30. Both are unmet for a new decision.
- Liquidity status stays `not_applied` while no subnet weight is stored.
- `execution_enabled` stays false. A policy is not activated without a stored governance version and a separate approval. `reactivate` still raises `approval`.
- Rebalance does not increase exposure. With no book, it posts nothing.

## Out-of-sample validation

- The analytics checkpoint remains the holdout and is not scored.
- Training does not search that holdout.
- `cross_subnet` stays false until a comparison stores per-subnet results. None are stored.
- Walk-forward folds stay 0. No test P&L is written.

## Acceptance criteria

- Phase 02 stores one rejected dataset and no filled return.
- Phase 03 stores covariance `unavailable` and no invented matrix.
- Phase 04 stores `INSUFFICIENT_DATA` with empty efficiency fields.
- Phase 05 stores six `unavailable` methods and calls no solver.
- Phase 06 stores `not_applied` and does not treat a stored impact of 0 as measured.
- Phase 07 stores `refused` and writes no approving risk decision.
- Phase 08 stores `unavailable` and creates no trade.
- Phase 09 stores `not_observed`.
- Phase 10 stores `not_scored` and leaves `cross_subnet` false.
- Phase 11 stores `not_opened` and opens no account.
- Phase 12 shows those stored words and refuses POST.
- Phase 13 stores `refused` and activates no policy.
- Phase 14 passes the new tests and the Mission 16 decision test, then rolls back. The chain gap is unchanged. `execution_enabled` stays false.

## Sequence

02 rejected dataset, 03 unavailable covariance, 04 insufficient efficiency, 05 unavailable optimization, 06 unapplied liquidity, 07 refused risk budget, 08 unavailable rebalance, 09 unobserved stress, 10 unscored validation, 11 unopened experiment, 12 page, 13 refused promotion, 14 acceptance. Each phase starts only after the previous one is approved. Resuming job 109 is a separate data repair and is not folded into these phases.
