# Mission 13 Phase 01 audit

Read on 2026-11-22 from `btis_test`, revision `0023_research_approvals`. No implementation file was changed. `execution_enabled` stays false. The chain was not called. Production was not migrated.

Mission 12 is implemented. Its research rows were rolled back, so the dataset, hypothesis, comparison, approval, fold, and trial tables are empty. The selection rules below use the stored warehouse and the two remaining simulations, not a row that the tests removed.

## Inventory

| System | What exists | What a portfolio can use |
| --- | --- | --- |
| BTIS | 9,123 contiguous blocks, 9,549,351–9,558,473. No gap. | Blocks through the stored head. |
| BTAS | Analytics checkpoints are all 9,555,569, which is 2,904 blocks behind the stored head. 247 distinct five-minute buckets. Regimes 0. Correlations 0. Six runtime quotes. | Candles and flows through the checkpoint. A regime or correlation weight has no stored input. |
| BTSS | Twelve strategies, all `RESEARCH`. 1,536 signals at block 9,555,569, all `UNVALIDATED`, none with execution enabled. The registry refuses `VALIDATED`. | The stored decisions. A null expiry stops BTRS. |
| BTBS | Runs 80 and 82 are `buy_and_hold` on blocks 9,555,400–9,555,569. Run 80 net P&L is 0 with no fill. Run 82 net P&L is −19,248,739 rao. Sharpe is empty. `compare` refuses a mismatched window, capital, or execution model. `walk` purges a label that reaches the test segment. `promote` opens a paper account only after an approved review. | Those two runs. No stored fold, trial, or approved review. |
| BTRS | `evaluate` returns APPROVE, REDUCE, or REJECT. The budget is `floor(equity * r / d)` only when both caps are set. A missing expiry, regime, correlation, or quote rejects. Correlation needs at least 30 observations. Spot older than 5 blocks rejects. | 0 policies and 0 decisions. `r` and `d` are unset. |
| BTPS | `open_account` posts one virtual TAO deposit and replays the journal. The same name and amount returns the stored account. The statement says the account is not a blockchain transaction. | 0 accounts. `promote` writes none without an approved review. |
| BTES | Unsigned dry-run machine. Live execution is not implemented. | 0 orders. |

The only stored allocation rule is `app/strategy/rotation.py`. Each chosen subnet receives `1 / (n + 1)` and cash receives the remainder, so the weights sum to 1. A missing ratio blocks the universe. All 128 stored rotation signals are BLOCKED, so that rule has not produced a weight on this warehouse. `app/backtesting/multisubnet.py` spends one TAO balance in block order and leaves the ledger unchanged when a spend is rejected.

## Research readiness

No strategy has the evidence Mission 12 required before paper promotion.

- `hold_tao` and `buy_and_hold` are baselines. Their comparison return differences were left empty. They are not selected by return.
- `momentum` can be marked ready for research, and it still fails out-of-sample P&L, a stored fee rate, an approving risk decision, a stable fold pair, and a per-subnet result.
- `mean_reversion` stays blocked while the regime table is empty.
- The machine-learning gate stays closed.
- 247 five-minute buckets are short of the 289 buckets the regime, correlation, and score jobs require. Covariance and a correlation matrix are not stored. The documented correlation rule needs at least 30 aligned pairs and refuses a zero-variance pair. That rule is not given a stand-in.

## Root causes

- Mission 12 persisted experiments only inside tests that rolled back. The page therefore has no stored experiment.
- The analytics window ends at 9,555,569. Later pool snapshots are not a research dataset.
- No test P&L was observed, so walk-forward equity stays empty.
- No risk policy sets `r` and `d`, so every buy stops on `risk_budget_not_configured`.
- Quotes exist for six sizes. A missing quote is a rejection, not a zero fee.
- There is no candidate table, no portfolio version, no weight history, and no rebalance record.
- Rotation is a single-strategy ranker. It is not a multi-strategy book, and it is blocked on the stored pass.

## Proposed architecture

Stay on `btis_test`. Add a candidate record that points at a hypothesis and copies the Mission 12 checks. A candidate is `rejected` while any of those checks fails. Nothing is selected because it has the highest stored return. `mean_reversion` stays rejected while regimes are absent. The machine-learning rule stays out.

The first portfolio is the interpretable baseline: unallocated TAO, weight 1 on cash, weight 0 on every subnet. Weights are integer basis points that sum to 10,000. A later equal-weight book may use the rotation identity, `1 / (n + 1)` for each selected name and the remainder in cash, only after a candidate is `selected`. With no selected candidate, the book stays all cash. Construction does not read a block after the dataset checkpoint. The holdout block 9,555,569 stays outside selection.

Every proposed paper order still calls `app.risk.decision.evaluate`. An unset budget, a missing expiry, or a missing quote rejects the order. The allocator does not set `execution_enabled`. A paper account is opened only by `promote` after an approved review. No dry-run broadcast is created.

Mean-variance, a robust covariance, and a volatility target stay out of this mission until a correlation row exists and a formula is already in `docs/MARKET_CALCULATIONS.md` or `docs/btas/ANALYTICAL_METHODS.md`. No new covariance formula is introduced to fill the empty table.

## Affected files

Phase 02 adds `btbs.strategy_candidates` in a migration after `0023_research_approvals`, and a writer beside `app/backtesting/promotion.py`. Phase 03 adds `btbs.portfolio_versions` and `btbs.portfolio_weights` beside `app/strategy/rotation.py` and `app/backtesting/multisubnet.py`. Later phases call `app.risk.decision`, `app.paper.account`, and `app.backtesting.compare`. The simulations page in `app/api/btbs_page.py` gains the stored candidates and the cash weight. No change under `app/blockchain/` adds a signer.

## Mathematical methods

- Rotation weight: each selected subnet gets `1 / (n + 1)`, and cash gets the remainder.
- Risk budget: `floor(equity_rao * r / d)` rao. Unset `r` or `d` stays unset.
- Fee: `gross_input_rao * fee_rate // 65535`. A null stored fee stays null.
- Correlation, when a row exists: Pearson or Spearman on aligned simple returns, empty below 30 pairs. None are stored.
- Sample volatility divides by `n − 1`. Sharpe stays empty while `btbs.risk_free_per_period` is null.
- A reshuffle describes the supplied trades and is not a forecast.
- Capital conservation: allocated basis points plus the cash residual equal 10,000. A rejected spend does not change the paper ledger.

## Risk, concentration, and liquidity

- BTRS is the only path from a proposed order to a paper fill.
- One subnet weight cannot exceed the cash-share rule of the active policy. The all-cash policy puts 10,000 basis points in cash.
- A quote larger than the stored TAO reserve, or a quote older than 5 blocks, rejects.
- Drawdown halts only when `max_drawdown_rao` is set. It is not set.
- Emergency paper halt stays sticky. Resume after a stop raises `stopped`.
- Specs outside {491, 492, 493} reject.
- `execution_enabled` stays false on the candidate, the portfolio, the account, and the order.

## Acceptance criteria

1. A candidate row names its hypothesis, dataset checksum, and each Mission 12 check. A failed check stores `rejected` and no paper account.
2. No candidate is selected from run 82's P&L, or from any other single return.
3. The stored portfolio's basis points sum to 10,000. With no selected candidate, cash is 10,000.
4. A proposed buy without `r` and `d` is rejected by BTRS and posts no paper fill.
5. A missing quote stays a rejection. The fee identity is the integer division above.
6. A rebalance of an unchanged all-cash book stores no trade.
7. `promote` without `state = approved` writes no account and no dry-run order.
8. The page shows the stored rejection and the cash weight, and it leaves an empty experiment empty.
9. `execution_enabled` stays false. The signing scan still finds no submit path in the paper, risk, and execution packages.

## Testing strategy

Database tests use `btis_test`, roll back, and do not open a chain socket. They do not set `VALIDATED`. They do not start the collector. One test builds the candidate from the stored checkpoint and expects `rejected`. One test checks that basis points sum to 10,000. One test sends a buy through `evaluate` with `r` and `d` unset and expects the rejection. The existing promotion test still expects no paper account. `tests/test_mission10_isolation.py` stays in the acceptance run.

## Recommended sequence

- Phase 02. Record candidates. Reject every current hypothesis that fails a Mission 12 check. Do not select on return.
- Phase 03. Store the all-cash portfolio. Keep the rotation identity for a later selected set.
- Phase 04. Leave mean-variance and covariance unbuilt while the correlation table is empty.
- Phase 05. Route any proposed order through BTRS. An unset budget rejects.
- Phase 06. Store a rebalance policy that does not trade an unchanged cash book. Fees stay stored quote integers.
- Phase 07. Open a paper experiment only from an approved review. The current reviews do not qualify.
- Phase 08. Attribute from the paper ledger. An empty experiment stores no performance.
- Phase 09. Show the stored candidates and the cash weight on the simulations page.
- Phase 10. Run the rejection, capital-sum, BTRS, and promotion tests.

Collecting the missing buckets, setting `r` and `d`, and assigning `VALIDATED` stay outside this plan. Mission 14 is not started.
