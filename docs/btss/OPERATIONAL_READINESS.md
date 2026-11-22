# BTSS operational readiness

Phase 05 is applied. Production database `btis` was not opened. `execution_enabled` stays false. Systemd units are not installed. The test-mode command is `docs/btss/STRATEGY_RUNBOOK.md`.

## Phase 05

`python -m pytest` on the safe set finished with **70 passed** in 1.35 seconds. The set is `tests/test_btss_operational.py`, `tests/test_btss_states.py`, `tests/test_strategy_coverage.py`, `tests/test_btss_contracts.py`, `tests/test_btss_phase05.py` through `phase13` and `phase15`, `tests/test_config.py`, `tests/test_workers.py`, `tests/test_deployment.py`, and the service-recovery tests for exit codes, test mode, and the advisory lock.

Those tests cover a missing checkpoint (503 `not_ready`), a repeated signal id, `execution_enabled` false, a future 5-minute bucket excluded from an earlier decision, a return of `110/100 - 1 = 0.1`, a null close staying null, mean-reversion z against the sample standard deviation, withheld volume, a stale candle, a missing flow window, a missing opening reserve, liquidity and machine learning rejected by configuration, and separate `strategies` and `live_blocks` locks. An interrupted strategy pass exits 0 before commit.

Deferred while the collector holds `live_blocks`: `tests/test_readiness.py`, `tests/test_btss_api.py`, `tests/test_btss_registry.py` (it rewrites the `live_blocks` checkpoint inside a transaction), `tests/test_btss_schema.py`, and the schema, live-block, analytics-pipeline, backtest-runner, auth, and backfill tests. They were not run.

## Close-out

Measured on `btis_test` after Phase 05. The collector `python -m app.workers.live --collect` was still running.

| Item | Value |
| --- | --- |
| `btss_registry` watermark | 9,555,569 |
| Signals | 1,536 |
| `execution_enabled` true | 0 |
| `VALIDATED` | 0 |
| Candle, flow, and whale checkpoints | 9,555,569 |
| `live_blocks` | 9,558,257 |
| Closed 5-minute spot buckets with a price | 247 |
| Regime rows | 0 |
| Score rows | 0 |
| Runtime quote rows | 4 |

The 2,688 blocks after the watermark are collected and not evaluated. Analytics has not moved, so another strategy pass stays `up_to_date`. Regime and score methods still need 289 closed buckets. The mixed-spec 12:45 America/New_York bucket is still absent, and momentum stays `BLOCKED` / `missing:close`.

BTBS already calls `app/strategy/replay.py`. The next integration stays inside that contract:

1. Pass a simulated clock and a synthetic portfolio. `point_in_time` drops rows after the clock. A replay stays `UNVALIDATED` with `execution_enabled` false.
2. Use `hold_tao` as the cash baseline. `buy_and_hold` stored `BUY` because the book was unobserved. That row is not an order.
3. Do not treat momentum, mean reversion, breakout, capital flow, whale, rotation, relative value, or fusion as entries until their stored reason is no longer a block. Liquidity has no stored strategy row. Machine learning stays on `data_gate`.
4. Settle a BTBS order only from a stored `liquidity_estimates` row at the decision block and size. Four quotes exist, all at block 9,555,569. A missing quote stays missing.
5. Run the deferred tests after the collector stops. Do not install systemd until that is approved separately. Do not point the strategy worker at database `btis`.

## Phase 03

A caught-up pass on `btis_test` logged `status=up_to_date` in 0.057 seconds. The watermark stayed 9,555,569. Signal count stayed 1,536, with `execution_enabled` false. `live_blocks` was 9,557,825, so the recorded lag was 2,256 blocks. Those blocks are past the candle checkpoint and were not evaluated. The `strategies` health row stores that watermark and lag.

The next pass, after analytics moves, evaluates at most 8 new finished 5-minute bars and stops at a bar that has no stored block. `SIGTERM` before commit rolls back. A database error is retried once. The `strategies` lock still makes a second pass exit 0. `btis-analytics.service` runs this command only after analytics exits 0. The unit is not installed.

## Phase 02 result

The decision block is the minimum of `live_blocks` and any stored `analytics_candles`, `analytics_flows`, and `analytics_whales` checkpoint (`app/strategy/coverage.py`). The pass on 2026-11-22 evaluated block 9,555,569. `live_blocks` was 9,557,417 at the end of the first pass and 9,557,513 after the replay. The `btss_registry` watermark stayed 9,555,569.

Closed 5-minute spot buckets are attached only when the bucket has ended by that block. A missing start remains in the grid. Flow volume is buy rao plus sell rao. A null side stays null, and a scanned zero stays zero. A fractional rao amount is left missing. Quotes, subnet regime labels, and 15-minute and 1-hour flow aggregates are attached only at or before the decision. Trade lists are not invented, so a nonzero flow window fails `reconcile`. Liquidity is not registered. The machine-learning rule remains `enabled: false`.

The pass stored 1,536 signals, all `validation_status` `UNVALIDATED` and `execution_enabled` false, input version `btss-publish-v2`. The replay stored zero new rows. `render_btss` against `btis_test` returns 200, shows watermark 9,555,569, and no longer contains `No strategy checkpoint.` The live request to `127.0.0.1:8766/btss` returned 303 to sign-in, so the browser session was not exercised.

| Strategy | Rows | Action | Reason |
| --- | --- | --- | --- |
| `hold_tao` | 128 | `HOLD` | `hold_tao` |
| `buy_and_hold` | 128 | `BUY` | `buy_and_hold`. The book is unobserved, so the existing baseline does not treat it as already long. This is not an order |
| `momentum` | 128 | `BLOCKED` | `missing:close`. The grid keeps the absent mixed-spec bucket, so a close is null |
| `mean_reversion` | 128 | `BLOCKED` | `regime`. No subnet regime row is stored |
| `breakout` | 79 / 49 | `BLOCKED` / `NO_SIGNAL` | `missing:close`, `missing:volume`, `missing:net_flow`, or `inside` |
| `capital_flow` | 74 / 54 | `BLOCKED` / `NO_SIGNAL` | `missing:15m`, `missing:1h`, `missing:previous_net`, `reconcile`, `emissions_only`, or `unconfirmed` |
| `whale` | 128 | `NO_SIGNAL` | `unconfirmed`. Opening reserve is attached. Whale trades are not reconstructed |
| `rotation` | 128 | `BLOCKED` | `missing:universe` |
| `relative_value` | 128 | `BLOCKED` | `missing:leg` |
| `regime` | 128 | `NO_SIGNAL` | `not_required`. No target strategy is set. The label is `unknown` |
| `fusion` | 128 | `BLOCKED` | `missing:price_momentum` |
| `machine_learning` | 128 | `BLOCKED` | `data_gate` |
| `liquidity` | 0 |  | Empty config is invalid, so the rule is not in the registry |

`tests/test_strategy_coverage.py`: 3 passed. The database readiness tests were not run while the collector holds `live_blocks`.

The watermark is the one evaluated block. Earlier bars are inputs to that decision. They are not stored as their own signals. Phase 03 is not started.

## Phase 01

Diagnostic record. The conditions below were measured before the pass.

## Why `/btss` says “No strategy checkpoint.”

`render_btss` returns 503 `not_ready` when `btss.strategy_checkpoints` has no row for consumer `btss_registry` (`app/api/btss_page.py`, `app/api/btss_read.py`). The research app reads `BTIS_RESEARCH_DATABASE_URL`, else `BTIS_TEST_DATABASE_URL`. That database name is `btis_test`.

On `btis_test` the table is empty. `btss.strategy_signals`, `btss.strategy_runs`, and `btss.strategies` are also empty. There is no strategy log under `logs/`. The unit files `btis-analytics.service` and `btis-analytics.timer` are not installed, and `/etc/btis` does not exist. The strategy pass has never committed on the database the page reads.

The writer is `python -m app.workers.strategies --run`. It calls `publish`, which inserts `StrategyCheckpoint(consumer="btss_registry")` only after at least one signal row is stored, and only when `live_blocks` exists (`app/strategy/publish.py`). `live_blocks` does exist. The missing checkpoint is not a missing collector. It is a pass that has never stored a signal on `btis_test`.

A manual run without `BTIS_MODE` is held to test mode. Test mode refuses a database whose name does not end in `_test`. The worker’s configured database name, from `BTIS_DATABASE_URL` in the project environment, is `btis`. The documented command, run as-is, exits 78 before it connects and cannot create the checkpoint the page is waiting for.

## Issue table

| Symptom | Cause | Evidence | Proposed fix, after approval | Files | Method | Acceptance | Risk |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Signals page: `not_ready` / `No strategy checkpoint.` | No `btss_registry` row on `btis_test` | `strategy_checkpoints` empty; 0 signals, 0 runs | Run the strategy worker only against the test database, and only after the watermark rule below is fixed | `app/api/btss_page.py`, `app/workers/strategies.py`, `app/strategy/publish.py` | Checkpoint key is the consumer name, not a block hash | Page stays 503 until a committed pass writes `btss_registry`. A pass that stores nothing leaves the 503 in place | Running `--run` with the project `BTIS_DATABASE_URL` is refused in test mode. Do not point it at `btis` |
| Worker has never completed | Units are not installed. No strategy log | `/etc/systemd/system/btis-analytics.service` absent. `deployment/systemd/btis-analytics.service` would run analytics, then `python -m app.workers.strategies --run`, as user `btis` | Keep units uninstalled. A later test-mode run uses `BTIS_MODE=test` and the test database URL | `deployment/systemd/btis-analytics.service`, `app/workers/strategies.py` | Advisory lock `strategies`. `LockHeld` exits 0 | The test database gains a checkpoint only from a committed `--run`. Production `btis` stays untouched | The live collector holds an advisory lock and is advancing `live_blocks`. It does not hold the `strategies` lock |
| One pass would stamp the watermark at the chain head | `publish` evaluates only the latest pool for each lifecycle, then `_mark` sets the watermark to `live_blocks.last_block` | `publish` loop uses `ingestion.last_block`. `_mark` writes that height | Do not run the worker until the watermark moves only across blocks whose lifecycles were evaluated | `app/strategy/publish.py` | Point-in-time pool is the latest snapshot at or before the decision block | Watermark equals the highest block included in the committed evaluation, not a later collected block | Approving `--run` as the code stands would mark the whole head after a single latest-block pass |
| Most rules cannot see BTAS history | `pool_context` passes `features=()`, `quotes=()`, `history_bars=0`, and empty closes, flows, whales, and regimes | `app/strategy/publish.py` `pool_context` | Attach stored candles, flows, whale events, quotes, and regime labels at or before the decision block. Leave a missing series absent | `app/strategy/publish.py` and the strategy modules | Each rule’s own formula, listed below | A missing series stores `BLOCKED` or `NO_SIGNAL` with a reason. It does not become a BUY | Filling those inputs is the difference between a checkpoint and a usable research signal |
| Liquidity rule is not in the research registry | `validate_config({})` requires positive `sizes_rao` and `min_reserve_rao` | `research_registry()` registers 12 names and not `liquidity` | Pass an approved size list and reserve minimum, or leave the rule unregistered | `app/strategy/liquidity.py`, `app/strategy/publish.py` | Impact is runtime `tao_slippage / size` | The registry either includes liquidity with an explicit config or the page says the method is not configured | Four quote rows exist for netuid 1 at block 9,555,569. They are not attached to a strategy context |
| Regimes and scores are still absent | 247 closed 5-minute buckets are stored. The methods require 289 | No `analytics_regimes` or `analytics_scores` checkpoint. `market_regimes` and `opportunity_scores` have 0 rows. `live_blocks` has moved to 9,556,409 while analytics checkpoints for candles, flows, and whales remain at 9,555,569 | Do not lower 289. Run analytics after collection closes enough new buckets | Existing analytics worker | 24h lookback is 288 buckets plus the base bucket | Regime and score rows appear only from that pass | Mean reversion blocks unless `context.regime == "range_bound"`. The regime filter reads supplied labels and does not classify prices |

## Strategies

Status in code is `RESEARCH` when `validate_config({})` succeeds. `VALIDATED` cannot be set by the registry. Nothing is `VALIDATED`. `execution_enabled` is false on every stored signal. The machine-learning rule rejects `enabled: true` and otherwise returns `BLOCKED` / `data_gate`.

| Strategy | Registered with `{}` | What the current publisher supplies | Result of a pass today |
| --- | --- | --- | --- |
| `hold_tao` 0 | Yes | Pool reserves | `HOLD` when the lifecycle is an open alpha AMM with positive reserves |
| `buy_and_hold` 0 | Yes | Pool reserves | `HOLD` on the same lifecycles |
| `momentum` 0 | Yes | No closes, volume, or net flow. `history_bars` is 0. Lookback is `max(26, 25)` | `BLOCKED` / `short_history` before the EMA |
| `mean_reversion` 0 | Yes | No closes, no regime. Lookback is 31 | `BLOCKED` / `short_history` |
| `breakout` 0 | Yes | No candles. Lookback is 20 | `BLOCKED` / `short_history` |
| `capital_flow` 0 | Yes | No flow windows. Windows default to 15m and 1h. Net flow is buy `tao_net` minus sell `tao_gross` | `BLOCKED` / `missing:15m` |
| `whale` 0 | Yes | No opening reserve and no whale trades. Fraction default 0.01, repeated observations 2 | `BLOCKED` / `missing:opening_reserve` |
| `rotation` 0 | Yes | No candidates. Cash is one share. A missing ratio stays missing | `BLOCKED` / `missing:universe` |
| `relative_value` 0 | Yes | No price legs. Entry z default −2. Minimum correlation 0.5. Beta uses `pearson` on the training window | `BLOCKED` for a missing leg |
| `regime` 0 | Yes | No regime history. It does not compute a label. Persistence default 2 | `NO_SIGNAL` / `not_required` when no target strategy is set |
| `fusion` 0 | Yes | No factors. Weights are 20/25/20/15/10/10 and sum to 100. The score is not a probability | `BLOCKED` when a required factor is absent |
| `machine_learning` 0 | Yes | No feature schema match. The fit gate is closed | `BLOCKED` / `data_gate` |
| `liquidity` 0 | No | Would require quotes and a configured size list | Not evaluated |

Momentum’s return, once closes exist, is the close ratio over `return_bars` minus one. Its EMAs use smoothing `2/(length+1)`, seeded by the first SMA. Mean reversion’s z is `(P − mean) / sample std` of the previous closes, excluding the current bar, with divisor `n − 1`. That is not the anomaly detector’s population standard deviation of returns. A zero-variance window returns no z and the action is `NO_SIGNAL`.

## Coverage the publisher would see

Blocks 9,549,351 through 9,556,409 are stored with no block-number gap. `live_blocks` is 9,556,409, spec 493, and is still advancing under the test collector. Candle, flow, and whale checkpoints remain at 9,555,569. Closed 5-minute spot buckets with a price: 247. The 12:45 America/New_York bucket is still absent because it mixes spec 492 and spec 493. `liquidity_estimates` has 4 rows, all fee-checked runtime quotes. Regime and score tables have 0 rows.

`pool_context` uses the latest pool snapshot at or before the ingestion block. It does not read candles, flows, whales, quotes, or regimes. Later blocks collected after a strategy pass are not included until another pass runs.

## Commands

Verified in this session, read-only:

- Research database name resolution through `research_database_url()`: `btis_test`.
- `research_registry()` registers the 12 names above and not `liquidity`.
- Counts on `btss.strategy_checkpoints`, `strategy_signals`, `strategy_runs`, and `strategies`.

Discovered in the repository and not executed:

```text
python -m app.workers.strategies
python -m app.workers.strategies --run
```

The first only checks configuration. It does not connect. The second is the pass. With the project environment it is test mode against database `btis` and is refused before connect. The safe form, after the watermark fix is approved, is test mode with the test database URL whose name ends in `_test`.

The uninstalled unit command is:

```text
python -m app.workers.analytics --run
python -m app.workers.strategies --run
```

## Acceptance criteria for a later phase

1. `/btss` remains 503 `No strategy checkpoint.` while `btss.strategy_checkpoints` has no `btss_registry` row.
2. A committed strategy pass on `btis_test` writes that row only for blocks whose lifecycles were evaluated, and does not move `live_blocks`.
3. Every stored signal has `execution_enabled` false and `validation_status` `UNVALIDATED`.
4. `hold_tao` can store `HOLD` from a positive reserve. Momentum, mean reversion, breakout, capital flow, whale, and liquidity store `BLOCKED` or `NO_SIGNAL` with a named reason while their inputs are absent.
5. Identical inputs, config hashes, and versions reproduce the same `signal_id` and action.
6. The worker is not run against database `btis`. Systemd units stay uninstalled.
