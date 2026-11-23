# Mission 14 Phase 01 audit

Read on 2026-11-22 from `btis_test`, revision `0030_experiment_attributions`. No implementation file was changed. `execution_enabled` stays false. The chain was not called. Production was not migrated.

## Inventory

| System | Stored state | What monitoring can use |
| --- | --- | --- |
| BTIS | 9,123 contiguous blocks, 9,549,351–9,558,473. Gap 0. `live_blocks` is 9,558,473. | Blocks through the stored head. |
| BTAS | Eight analytics checkpoints are 9,555,569, which is 2,904 blocks behind the stored head. 247 distinct five-minute buckets. Regimes 0. Correlations 0. Six runtime quotes. | Candles and flows through the checkpoint. A regime or correlation baseline has no rows. |
| BTSS | Twelve strategies, all `RESEARCH`. The registry accepts `DRAFT`, `RESEARCH`, and `DISABLED`, and refuses `VALIDATED`. 1,536 signals at block 9,555,569, all `UNVALIDATED`, all with a null expiry, none with execution enabled. 921 are `BLOCKED`, 128 are `BUY`. | The stored decisions. A null expiry stops BTRS. |
| BTBS | Runs 80 and 82 are completed `buy_and_hold` windows. Run 82 net P&L is −19,248,739 rao. Folds 0. Research datasets, approvals, candidates, portfolios, experiments, and attributions are empty after the Mission 13 tests rolled back. Sharpe stays empty while `btbs.risk_free_per_period` is null. | Those two runs. No frozen out-of-sample P&L. |
| BTRS | `evaluate` rejects a buy when the expiry, regime, correlation, quote, or budget is missing. The budget is `floor(equity * r / d)` only when both caps are set. 0 policies and 0 decisions. | The fail-closed path. `r` and `d` are unset. |
| BTPS | `snapshot` replays the journal and `reconcile` checks the legs. 0 accounts and 0 entries. | No paper ledger to evaluate. |
| BTES | 0 orders. Live execution is not implemented. | Nothing to monitor. |

Mission 12 and Mission 13 are implemented. Their experiment rows were rolled back. The Mission 13 weight field `drift_basis_points` records that the cash book did not change. It is not a performance-drift test.

`app/monitoring/incidents.py` stores one open incident per name and evidence, with severity `warning` or `critical`, and states `open`, `acknowledged`, `resolved`, and `suppressed`. The incident table has 0 rows. `record` is not called from the health check.

No CUSUM, sequential test, or `INSUFFICIENT_DATA` result exists in `app/`. `docs/btas/ANALYTICAL_METHODS.md` leaves realized volatility and a historical baseline unspecified, and it forbids a stand-in equation.

## Root causes

1. No paper account was opened, so there is no equity path, no closed trade, and no cost series to compare with a baseline.
2. No out-of-sample P&L is stored. Run 82 is an in-window loss, not a frozen reference distribution.
3. Regimes and correlations have no rows. 247 five-minute buckets are short of the 289 the regime, correlation, and score jobs require.
4. Every stored signal lacks an expiry, so BTRS rejects a buy before a size is chosen. `r` and `d` are unset, so a buy that reached the budget line would also reject.
5. Strategy status is `RESEARCH`. The Mission 14 states `CANDIDATE`, `PAPER_ACTIVE`, `WATCH`, `REDUCED`, `SUSPENDED`, and `RETIRED` are not stored. Nothing is `PAPER_ACTIVE`.
6. The incident writer can deduplicate an operational cause. It has no drift evidence to attach, and attaching run 82's loss would treat one in-window result as deterioration.

## Proposed architecture

Stay on `btis_test`. A baseline row is immutable and versioned. With no out-of-sample P&L, its status is `INSUFFICIENT_DATA`. It names the dataset checksum, the strategy version, and the block it was allowed to read. A later evaluation does not rewrite that row. Run 82's P&L is not copied in.

Performance evaluation calls `measure` and `describe` on the paper ledger. An empty ledger returns `INSUFFICIENT_DATA`. Net P&L, drawdown, Sharpe, and fees stay empty. Empty is not stored as zero. `btbs.risk_free_per_period` is not set. The reshuffle note stays a description of the supplied sample.

Drift detection stays separate from a risk action. CUSUM is not added, because it is not in `docs/MARKET_CALCULATIONS.md` or `docs/btas/ANALYTICAL_METHODS.md`. Until a sample has at least two closed paper trades, the drift result is `INSUFFICIENT_DATA`. A single loss is not a drift alert. The 289-bucket regime gate and the correlation floor `max(30, ceil(0.8 * n_expected))` stay as they are.

Feature and regime monitoring reports the stored gap: analytics end at 9,555,569, regimes are absent, and correlations have no rows. A stale checkpoint is a data-quality result. It is not labeled as a market-regime change.

An adaptive policy may keep the current rejection or block a new simulated entry. It may not raise `r`, set `d`, or increase exposure. Every exposure decision calls `app.risk.decision.evaluate`. Reactivation of a suspended strategy requires a later explicit approval. `execution_enabled` stays false.

Lifecycle rows use the six Mission 14 states and do not write `VALIDATED` or change `btss.strategies.status`. The current candidates stay `CANDIDATE`. No row starts as `PAPER_ACTIVE`. A `SUSPENDED` row cannot open a paper position. A repeated transition returns the stored row.

Alerts reuse `operational_incidents` for deduplication. An `INSUFFICIENT_DATA` result does not open a drift incident. The suggested action remains to read the stored evidence.

## Affected files

Phase 02 adds `btbs.monitoring_baselines` after revision `0030_experiment_attributions`, on `ResearchTables`, so revision `0005` does not create it. Later phases add observation, drift, lifecycle, and alert tables beside `app/backtesting/attribution.py`, `app/risk/decision.py`, and `app/monitoring/incidents.py`. The simulations page in `app/api/btbs_page.py` gains a read-only section. No change under `app/blockchain/` adds a signer. No production migration.

## Mathematical methods

- Simple return is the equity change divided by the previous equity. `measure(())` leaves the return empty.
- Sample volatility divides by `n − 1`. Sharpe and Sortino stay empty while `btbs.risk_free_per_period` is null. They are not annualized.
- `describe` on no closed trades returns the reshuffle note and does not split a train and a test segment. The note does not predict a later return.
- Fee identity: `gross_input_rao * fee_rate // 65535`. A missing quote rejects. A missing fee stays empty.
- Risk budget: `floor(equity_rao * r / d)` only when both caps are set.
- Correlation, when a row exists: Pearson or Spearman, empty below `max(30, ceil(0.8 * n_expected))` aligned pairs. None are stored.
- Regime labels need 289 closed five-minute buckets. 247 are stored.
- Weight drift in Mission 13 is the basis-point gap of a book. It is not a return CUSUM.

## Data-quality rules

- A block after the baseline checkpoint is not read.
- A null expiry, a missing quote, a spot older than 5 blocks, or a spec outside {491, 492, 493} rejects.
- Fewer than two closed paper trades, fewer than 289 five-minute buckets, or a correlation below its pair floor yields `INSUFFICIENT_DATA`.
- Repeated monitoring of an empty sample does not open a new incident. The existing unique open name and evidence stay the deduplication rule.
- A short-term loss, including run 82, is not stored as drift.

## Risk, lifecycle, and approval

- BTRS is the only path from a monitoring result to a change in permitted size.
- Allowed monitoring states are `CANDIDATE`, `PAPER_ACTIVE`, `WATCH`, `REDUCED`, `SUSPENDED`, and `RETIRED`.
- The stored strategies remain `RESEARCH`. None become `PAPER_ACTIVE` or `VALIDATED`.
- `SUSPENDED` opens no paper position. Leaving `SUSPENDED` requires an explicit later approval.
- Exposure is not increased. `r` and `d` stay unset.
- `execution_enabled` stays false on the baseline, the drift row, the lifecycle row, and the incident.

## Acceptance criteria

1. A baseline row is immutable. A second call returns it. Its status is `INSUFFICIENT_DATA` while no out-of-sample P&L is stored.
2. Run 82's P&L is not written into the baseline.
3. An empty paper ledger evaluates to `INSUFFICIENT_DATA`. Net P&L, drawdown, Sharpe, and fees stay empty.
4. A drift row stays `INSUFFICIENT_DATA` below two closed trades. It does not open a risk decision by itself.
5. The regime report says the 289-bucket gate is unmet. It does not invent a label.
6. A proposed buy still goes through `evaluate`. An unset budget rejects it. No paper fill is posted.
7. A lifecycle row for the current book is `CANDIDATE`. A `SUSPENDED` transition cannot open an account. Reactivation without a new approval is refused.
8. Repeating an insufficient result does not insert a second open incident.
9. The page shows the stored `INSUFFICIENT_DATA` result and leaves an empty table empty.
10. `execution_enabled` stays false. The signing scan still finds no submit path.

## Testing

Database tests use `btis_test`, roll back, and do not open a chain socket. They do not set `VALIDATED`. They do not start the collector. One test freezes the baseline and checks that a second call does not replace it. One test evaluates the empty ledger. One test sends a buy through `evaluate` with `r` and `d` unset. One test refuses reactivation. `tests/test_mission10_isolation.py` stays in the acceptance run.

## Recommended sequence

- Phase 02. Freeze an `INSUFFICIENT_DATA` baseline. Do not copy run 82.
- Phase 03. Evaluate the empty paper ledger as `INSUFFICIENT_DATA`.
- Phase 04. Record drift as `INSUFFICIENT_DATA` below two closed trades. Leave CUSUM unbuilt.
- Phase 05. Report the stale analytics checkpoint and the absent regimes as data quality.
- Phase 06. Keep BTRS as the only exposure gate. Do not increase exposure.
- Phase 07. Store `CANDIDATE`. Refuse a suspended strategy's new position and an unauthorized reactivation.
- Phase 08. Deduplicate incidents. Do not alert on an insufficient sample.
- Phase 09. Show the stored result on the simulations page.
- Phase 10. Run the immutability, empty-ledger, BTRS, reactivation, and signing tests.

Collecting the missing buckets, setting `r` and `d`, and assigning `VALIDATED` stay outside this plan. Mission 15 is not started.
