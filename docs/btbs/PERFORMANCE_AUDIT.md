# Mission 06 — Phase 01 audit

Phase 02, after approval, stored run 80 on `btis_test`. No signal or checkpoint was rewritten, production database `btis` was not opened, and the chain was not called. `execution_enabled` stays false.

## Phase 02 result

`buy_and_hold` on netuid 1, blocks 9,555,400–9,555,569, 100 TAO capital, 10 TAO orders, `--stored-quotes-only`. Status `completed`. Seven decision points, each a rejected BUY with reason `no_quote`. The stored signal is at block 9,555,569, and the 5-minute clock stops on the first block at each bar end (9,555,406, 9,555,431, 9,555,456, 9,555,481, 9,555,506, 9,555,531, 9,555,556). Block 9,555,569 falls between those points, so the run records `signal_off_clock` and does not copy that BUY onto another block. Total return is 0 because start and end equity are both 100 TAO. Sharpe, Sortino, win rate, and profit factor stay empty. Signal count remains 1,536. The checkpoint remains 9,555,569.

`--stored-quotes-only` rejects a missing quote. The CLI also refuses to execute when `btss_registry` has no watermark (`no_strategy_checkpoint`). Replay order is bar end, then netuid. A stored action is compared at the same lifecycle and block and does not replace the replay.

## What the two empty screens were

The Signals page text `No strategy checkpoint.` is the 503 from `render_btss` when `btss.strategy_checkpoints` has no `btss_registry` row. That row now exists on `btis_test` at block 9,555,569. The screenshot in the mission predates the strategy pass. The research server was later stopped and then started again; a refused connection is the server process, not a missing checkpoint.

The Simulations page text `No stored runs.` is `render_btbs` when `btbs.backtest_runs` is empty and no filter is set. The table is empty. The engine, CLI, and page are present. No run has been stored.

## Databases

| Role | Database name |
| --- | --- |
| `BTIS_DATABASE_URL` (collector and strategy worker default) | `btis` |
| Research API and `python -m app.workers.backtest` | `btis_test` |

The backtest command refuses to run when those two URLs are the same. They are not. A manual strategy command without `BTIS_MODE` is test mode and refuses `btis`.

## Issue table

| Symptom | Root cause | Proposed fix, after approval | Files | Math | Acceptance | Risk |
| --- | --- | --- | --- | --- | --- | --- |
| Signals once showed `not_ready` / `No strategy checkpoint.` | No `btss_registry` row had been committed. `publish` writes that row only after a pass stores a signal. The default worker URL is `btis`, which test mode refuses | Keep the existing checkpoint. Do not insert another by hand | `app/api/btss_page.py`, `app/strategy/publish.py`, `app/workers/strategies.py` | Checkpoint key is the consumer name | `/btss` stays 503 while the row is absent. It is 200 on `btis_test` now | Pointing `--run` at `btis` is refused in test mode |
| Simulations shows `No stored runs.` | `btbs.backtest_runs` has 0 rows. The page does not start runs | Run the existing CLI only against `btis_test`, after the quote and coverage gates below are accepted | `app/api/btbs_page.py`, `app/workers/backtest.py` | None | An empty table still renders `No stored runs.` A stored row replaces that text | A run writes `btbs` on `btis_test` only |
| Stored signals are one decision, not a history | All 1,536 signals share `as_of_block` 9,555,569. Each has `as_of`, strategy version `0`, a config hash, and `input_version` `btss-publish-v2`. All are `UNVALIDATED`. All have `expires_at` NULL. None have `execution_enabled` | Do not synthesize earlier signals. A backtest may use a stored signal only at that block. Other bars stay skipped with a reason | `app/strategy/publish.py`, `app/database/models/btss.py` | Signal id is the hash of strategy, version, lifecycle, as-of block, config hash, and input version | Two reads of the same row return the same id and action. A bar with no stored signal does not become a BUY | Treating the watermark as a bar-by-bar history would overstate coverage |
| BTBS does not read `btss.strategy_signals` | The runner loads `research_registry()` and calls `evaluate` on warehouse context. No backtesting module selects `StrategySignal` | Keep re-evaluation for the simulation clock, and record when it disagrees with the stored signal at block 9,555,569. Do not copy the stored action onto other blocks | `app/backtesting/runner.py`, `app/backtesting/replay/clock.py`, `app/strategy/replay.py` | Same `evaluate` function. `point_in_time` drops rows after the clock | A decision at block N cannot see a candle whose bucket ends after N. A stored signal at 9,555,569 is not applied at another block | Re-evaluation can BUY where the stored pass was BLOCKED, because the warehouse context is richer than `pool_context` was |
| Fills have almost no quotes | `liquidity_estimates` has 4 rows: lifecycle 2, block 9,555,569, direction `tao_to_alpha`, sizes 1, 10, 100, and 1,000 TAO. No `alpha_to_tao` row | Settle only with `settle_quote`. A missing quote is `no_quote`, not a constant-product fill | `app/backtesting/execution/runtime_quote.py`, `app/workers/backtest.py` | Fee check is `size_rao * fee_rate // 65535`. Output is the stored runtime integer | A BUY at that block and one of those sizes can fill. Every other request is rejected with a reason. `execution_enabled` stays false | `chain_fetcher` calls the chain for missing quotes. Phase 02 must not do that until approved. Stored quotes alone are enough for a fail-closed run |
| Momentum and several other rules are blocked on this dataset | The 5-minute grid keeps the absent mixed-spec bucket, so momentum is `missing:close`. Mean reversion is `regime` (0 regime rows). Machine learning is `data_gate`. Liquidity is not registered | Leave those actions BLOCKED. Do not lower the 289-bucket gate and do not invent the 12:45 America/New_York candle | `app/strategy/momentum.py`, `app/strategy/mean_reversion.py`, `app/strategy/ml.py`, `app/strategy/publish.py` | Momentum return is `P_t / P_(t-k) - 1`. Mean-reversion z is `(P - mean) / sample std` of the prior closes, divisor `n - 1` | A null close stays `BLOCKED`. A zero-variance window stores no z | Filling the hole with a neighboring close would change the signal |
| Sharpe and Sortino are undefined, not zero | `btbs.risk_free_per_period` is null. `_ratio_of_mean` and `_sortino` return None without it | Leave the rate unset until a rate is approved. The page already says they stay empty | `config/base.yaml`, `app/backtesting/metrics.py`, `app/api/btbs_page.py` | Total return is `(end - start) / start` when there are no deposits. Max drawdown is peak equity minus the later trough, in rao. Win rate is winning closes over closed trades, null when there are no closes. Profit factor is gross wins over absolute gross losses, null when there are no losses | A null metric renders withheld. A completed run with no fills stores warning `no_fills` and status `completed` | Setting the risk-free rate to 0 without approval would print a Sharpe that the code currently refuses |
| The page has no `insufficient_data` or `completed_no_trades` state | Empty history is `No stored runs.` A failed run is status `failed` plus `run.error`. No fills are a warning on a completed run, not their own status | After a real run exists, show `no_fills` as its own sentence. Do not add a fake run to demonstrate it | `app/api/btbs_page.py` | None | `No stored runs.` remains exact while the table is empty | Adding states before a row exists does not change the current screen |

## Coverage the simulator would see

Blocks 9,549,351 through 9,558,473 are stored with no number gap. Spec 492 has 59 blocks and spec 493 has 9,064. `live_blocks` is 9,558,473. Candle, flow, and whale checkpoints remain 9,555,569. Closed 5-minute spot buckets with a price were 247 when last counted for the strategy pass; analytics has not advanced. Regime rows are 0. Score rows are 0.

`load` refuses a range whose end is above `live_blocks`, whose first or last block is missing, or whose preflight reports a hard failure. Soft gaps such as a missing fee are recorded on the manifest and do not, by themselves, abort the run. Unsupported specs are  anything outside {491, 492, 493}.

## Commands verified as read-only

Database names were resolved through `load_config` and `research_database_url`. Counts used `SELECT` on `btis_test` only.

Discovered and not executed:

```text
python -m app.workers.backtest list
python -m app.workers.backtest run --strategy buy_and_hold --netuids 1 --from-block FROM --to-block TO --capital-tao 100 --order-size-tao 10
```

`list` reads `btbs.backtest_runs` on the research database. `run` writes that database and, when a quote is missing, calls the chain. Neither was run in this audit.

## Ordered plan, after approval

1. Do not create signals, checkpoints, or runs by hand.
2. Add a regression that an empty `backtest_runs` table still renders `No stored runs.`, and that a missing `btss_registry` row still returns 503.
3. Run one fail-closed simulation on `btis_test` only, using a stored quote size, a range that ends at or before block 9,555,569, and no chain fetch. Expect rejected `no_quote` orders except where a stored quote matches the decision block and size. Expect `execution_enabled` false.
4. Compare that run's decision at block 9,555,569 with the stored signal for the same strategy and lifecycle. Record a disagreement. Do not overwrite the stored signal.
5. Leave Sharpe unset. Leave liquidity unregistered. Leave the mixed-spec candle absent.

## Blockers

- No approved risk-free rate, so Sharpe and Sortino stay null.
- No `alpha_to_tao` quote, so a simulated sell cannot fill.
- Stored signals exist at one block only.
- The collector-conflicting tests from the strategy audit are still unrun.
- Chain quote fetches and any write to `btbs` wait for approval.
