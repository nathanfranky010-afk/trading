# BTSS progress

## Phase 01 — BTIS and BTAS readiness audit

Status: **accepted** when Phase 02 was requested.

### What was inspected

- Mission specification `/home/nathan/Downloads/BTSS_Cursor_Prompt.md`.
- Working tree on branch `main` at `c94b2a0`. `git status` shows 120 deletions and one `.gitignore` modification. Those deletions remove the `BTIS/app` collector, chain reader, and processing libraries that `HEAD` still contains. The root `app/` tree is the code the current tests import.
- Read-only SQL against database `btis` with the reader role on 2026-11-19. The migrate role was used only to read `alembic_version`. Production was not migrated.
- `docs/MARKET_CALCULATIONS.md`, the BTAS modules under `app/analytics/`, and `BTIS/docs/btas/PROGRESS.md`.

### Warehouse, measured

| Fact | Value |
| --- | --- |
| Alembic revision on `btis` | `0001_initial_schema` |
| Alembic revision on `btis_test` | `0003_btas_contracts` |
| Blocks | 208, numbers 9,541,914–9,542,121, spec 491 only, 0 null parents |
| Block times | 2026-11-19 11:45:24 through 12:26:48 America/New_York |
| Checkpoint | `live_blocks` = 9,542,121. No `analytics_%` or `btas_analysis` row |
| Lifecycles | 128 `alpha_amm`, 1 `root`, 0 ended |
| Root | netuid 0, mechanism 0, `registered_at_block` 0 |
| Pool snapshots | 25,671 rows, 199 blocks, 129 lifecycles, blocks 9,541,923–9,542,121 |
| Filled pool fields | reserves, emissions, volume counter, moving-price bits, `dynamic_info` |
| NULL on every pool row | `spot_price_rao`, `fee_rate`, `gamma_price_bits`, `quote_weight_bits` |
| Subnet snapshots | 387 rows, blocks 9,541,922–9,541,948 only |
| Stake events, unclassified | StakeAdded 376, StakeRemoved 412, StakeTransferred 120, StakeSwapped 19, StakeMoved 16, StakeAndHotkeyTransferred 9, Transfer 1,567 |
| Empty derived tables | `market_transactions`, `market_candles`, `capital_flows`, `whale_events`, `technical_indicators`, `alpha_price_history`, `tao_price_history`, `trading_features`, `market_anomalies` |

BTAS tables from revision `0003` are present on `btis_test` and absent from production `btis`. The analytics functions were exercised with fixtures. They have not been run on this warehouse.

### Tests

No new test. Phase 01 does not add behavior to test. The last recorded root-suite result, from the BTAS handoff, is **58 passed, 1 warning in 4.61s**. That run is not a BTSS test.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Actual interfaces, coverage, and blockers documented | Yes |
| No strategy implementation | Yes |
| No production migration and no live order path | Yes |

## Phase 02 — Architecture contracts

Status: **accepted** when Phase 03 was requested.

### What was added

`app/strategy/contracts.py` holds the snapshot, decision, signal, and outcome types. `signal_from` sets `validation_status` to `UNVALIDATED` and `execution_enabled` to false. The signal id is a hash of the strategy name, version, lifecycle id, cutoff block, config hash, and input version. A pending outcome keeps both scenario returns NULL.

`UnconfiguredStrategy` accepts an empty parameter map and returns `BLOCKED` with `no_rule_configured`. A non-empty map raises `ConfigError` before evaluation. `evaluate` does not open a socket, read the clock, or write the database. No trading rule was added. No schema was created. Production `btis` was not migrated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **62 passed, 1 warning in 3.23s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Contracts match `INTEGRATION_CONTRACTS.md` | Yes |
| Evaluation has no socket, clock, or write | Yes |
| Replay yields the same signal id | Yes |

## Phase 03 — Database

Status: **accepted** when Phase 04 was requested.

### What was added

`app/database/models/btss.py` and migration `0004_btss_schema` create schema `btss`. Signals reference `btis.subnet_lifecycles` and do not cascade. `execution_enabled` must be false. `score_is_probability` must be false. A pending outcome cannot store a scenario return. The idempotency key is strategy version, lifecycle, cutoff block, and input version.

The test database was upgraded to `0004_btss_schema`, downgraded to `0003_btas_contracts`, and upgraded again. Downgrade removes schema `btss` and leaves `btis.blocks`. Production database `btis` was read after the suite and is still `0001_initial_schema`, with no `btss` schema.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **63 passed, 1 warning in 7.01s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed. The signal insert in the schema test rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Upgrade and downgrade on `btis_test` | Yes |
| Production `btis` unchanged | Yes. Revision remains `0001_initial_schema` |

## Phase 04 — Registry and eligibility

Status: **accepted** when Phase 05 was requested.

### What was added

`app/strategy/registry.py` registers a strategy as `DRAFT`, `RESEARCH`, or `DISABLED`. `VALIDATED` cannot be set here. `validate_config` runs before `evaluate`. A disabled strategy returns no signal. `app/strategy/eligibility.py` blocks a lifecycle that is not an open `alpha_amm`, a missing or non-positive reserve, a short history, a missing required feature, and a missing or incomplete quote. A NULL reserve is not treated as zero. One strategy exception is recorded and the next strategy still runs.

`advance_checkpoint` writes `btss.strategy_checkpoints` consumer `btss_registry`. It reads `live_blocks` and does not write it. A stop after two blocks leaves the watermark at 2. The next call finishes at 5. No momentum or mean-reversion rule was added.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **66 passed, 1 warning in 3.84s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed. The checkpoint write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Invalid config fails before evaluation | Yes |
| A stop resumes from the BTSS checkpoint | Yes |
| `live_blocks` does not move | Yes |

## Phase 05 — Momentum and mean reversion

Status: **accepted** when Phase 06 was requested.

### What was added

`app/strategy/momentum.py` compares a fast EMA and a slow EMA. The seed is the mean of the first length closes, then the smoothing weight is `2/(length+1)`. Research defaults are 12 and 26, a 24-bar simple return, a volume ratio above 1.5, and positive net flow. A series shorter than the slow length returns `NO_SIGNAL`. Equal EMAs do not enter or exit. A zero current volume does not enter. A falling pair emits `SELL` only when a long holding is observed.

`app/strategy/mean_reversion.py` computes z from the previous closes, excluding the current close, with the sample standard deviation. Defaults are a 30-close window, entry at z <= -2, exit at z >= -0.25, and invalidation at z <= -3. A zero-variance window has no z. Any regime other than `range_bound` blocks the rule, including a bearish label on a down move.

The closes in the tests are constructed. Spot on the warehouse is still NULL, so these rules were not run on stored blocks. They are not validated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **68 passed, 1 warning in 4.08s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Rising, flat, falling, missing, and zero-volume fixtures | Yes |
| No signal before warm-up | Yes. Ten rising closes do not signal |
| Zero variance has no z | Yes |
| Threshold boundaries | Yes. Close 0 against priors 1, 2, and 3 has z -2 and is an entry. Close -1 has z -3 and is invalidated |

## Phase 06 — Flow and whale

Status: **accepted** when Phase 07 was requested.

### What was added

`app/strategy/capital_flow.py` requires the configured intervals, by default 15 minutes and 1 hour. The factor is trade net divided by that interval's opening TAO reserve. Both intervals must be positive and higher than their previous net. A reserve increase with a zero trade net returns `NO_SIGNAL` with reason `emissions_only`. A missing interval blocks. The stated net must equal buy `tao_net` minus sell `tao_gross`. Transfers are not in that sum.

`app/strategy/whale.py` counts successful buys and sells per coldkey. A failed event, a repeated event index, and a stake transfer do not add to accumulation. Two coldkeys are not merged. Entry needs two buys from one coldkey, one of them at least 1 percent of the opening reserve, and a positive flow or a rising close. A single accumulator is labeled `single_wallet`. That label is not an intent claim. Distribution emits `SELL` only when a long holding is observed.

Neither rule was run on the stored events. The warehouse still has no classified trade rows. Percentile and price-impact whale gates are still not applied.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **70 passed, 1 warning in 4.11s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Emissions-only reserve growth is not a buy | Yes |
| A missing interval blocks | Yes. The 1-hour window was absent |
| The aggregate matches the underlying trades | Yes. A transfer that does not match the stated net is blocked |
| Failed, duplicate, and non-trade events are not accumulation | Yes. A duplicated buy stays one buy |

## Phase 07 — Breakout and rotation

Status: **accepted** when Phase 08 was requested.

### What was added

`app/strategy/breakout.py` sets the breakout level to the maximum high of the previous candles. The default window is 20 and the tests use 2. The current candle is not inside that maximum. A close of 12 against a prior high of 10, with relative volume 2 and positive flow, is a buy. A high of 12 with a close of 10 is a wick and is not a buy. A stale bar blocks. A spot bar beside an execution bar blocks. If the previous close had cleared the high before it and the current close is back at that high, a held long is a sell.

`app/strategy/rotation.py` scores an open Alpha lifecycle as `relative_strength + flow_ratio - risk_penalty`. The default list is the top 3 and the interval is 4 hours. Cash receives one share along with each selected name. One selected name therefore keeps half in cash. An ended, reused, or inferred identity is not selected. A tie selects the lower lifecycle id. An equal score does not replace a holding. A candidate whose scenario advantage does not exceed entry cost plus exit cost is left out. An empty universe, or an eligible row with a missing ratio, blocks.

These rules were not run on stored blocks. The warehouse still has no candles and no relative-strength rows.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **72 passed, 1 warning in 4.58s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| The current bar is outside the prior range | Yes. The recorded prior high is 10 while the current high is 12 |
| Wick-only and stale candles | Yes |
| Ties break by lifecycle id | Yes. Lifecycle 2 outranks lifecycle 5 |
| Cash is an allowed weight | Yes. One selection leaves weight 0.5 in cash |
| Missing universe | Yes |

## Phase 08 — Liquidity and relative value

Status: **accepted** when Phase 09 was requested.

### What was added

`app/strategy/liquidity.py` reads runtime quote integers. Impact is slippage divided by size. The scenario return for a 1,000 rao entry and 1,100 rao of proceeds is 0.1. The quote's 10 rao fee is not added to the entry. A 10,000 rao quote whose slippage is 500 rao exceeds a 0.02 impact cap and blocks. A zero reserve blocks even when a spot price is present. A withheld quote is stale. The configured size list is still empty unless a caller sets it. No chain quote was requested.

`app/strategy/relative_value.py` fits beta on the training logs and applies it only to later prices. The long weight is 0.5 and cash is 0.5. The short weight is 0. A hedge whose short is unavailable blocks with `short_unavailable`. A beta that changes sign between the two training halves is unstable. A training correlation below the configured minimum is a broken pair. Timestamps that do not match block the pair. The reason is `long_only`. The rule was not fit on warehouse prices.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **74 passed, 1 warning in 4.03s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Quote fixtures, including a larger size | Yes. 1,000 rao passes and 10,000 rao blocks |
| Fees are not double counted | Yes. The entry cost is 1,000 rao and the return is 0.1 |
| Long-only | Yes. The short weight is 0 |
| A missing short leg is explicit | Yes |
| Unstable beta, a broken pair, and misaligned times | Yes |

## Phase 09 — Regime filter

Status: **accepted** when Phase 10 was requested.

### What was added

`app/strategy/regime.py` reads labels that the caller supplies. It does not turn prices into bullish, bearish, or range-bound. The BTAS regime row is still `uncertain` with evidence `none_configured`, and this filter reads `uncertain` as `unknown`.

Mean reversion is allowed only in `range_bound`. Momentum is allowed only in `bullish`. A strategy that is not in that map does not require confirmation, so unknown does not block it. Unknown blocks a strategy that does require confirmation.

A new label replaces the active one only after two consecutive blocks. One bullish block after two bearish blocks leaves the label bearish. A block after `as_of` is ignored. Two labels on the same block keep the earlier name in this order: unknown, low liquidity, high volatility, bearish, range-bound, bullish. A missing confidence stays NULL. The filter returns `NO_SIGNAL` when the label is compatible. It does not emit a buy.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **75 passed, 1 warning in 4.64s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Transitions use only blocks at or before `as_of` | Yes. A later bullish block is ignored |
| One new bar does not switch the label | Yes |
| Conflicting labels follow the documented order | Yes. Bullish and bearish on the same block stay bearish |
| Unknown blocks a strategy that requires confirmation | Yes. `uncertain` blocks mean reversion |

## Phase 10 — Fusion

Status: **accepted** when Phase 11 was requested.

### What was added

`app/strategy/fusion.py` combines six already-scaled factors. The weights are price momentum 20, capital flow 25, whale behavior 20, volume 15, technical indicators 10, and liquidity 10. The score is the weighted sum divided by the sum of the weights that are present. This step does not turn a raw measurement into a 0–100 factor. A missing required factor blocks and is not stored as zero. A duplicated name blocks, so one factor is not counted twice.

A liquidity failure blocks before the score. Factors of 100 still return `BLOCKED` with reason `veto`. The bands are exact: 80 is strong buy, 65 is buy, 40 is hold, 20 is sell, and 0 is strong sell. Sell and strong sell emit `SELL` only when a long holding is observed. With no holding they return `NO_SIGNAL`. The score is not a probability. Equal scores rank the lower lifecycle id first. An optional technical factor that is absent leaves coverage at 0.9 and does not change a score of 100 on the other factors.

The rule is not validated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **76 passed, 1 warning in 3.73s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Exact boundaries | Yes. 80, 65, 40, 20, and 0 map to the documented bands |
| Monotonicity | Yes. Raising every factor from 40 to 50 raises the score |
| Veto precedence | Yes. A liquidity failure blocks a score of 100 |
| Missing factors | Yes. A missing momentum factor blocks |
| Deterministic ranking | Yes. Lifecycle 2 outranks a tied lifecycle 5 |

## Phase 11 — Signal lifecycle

Status: **accepted** when Phase 12 was requested.

### What was added

`app/strategy/lifecycle.py` keeps a signal book. The stored signal stays `CREATED`. The current state is the last history row. A repeated idempotency key returns that history and does not append another row. A new open signal for the same strategy and lifecycle supersedes the previous open signal.

Expiry compares `expires_at` with the clock passed into `expire`. The book does not read the wall clock. A signal expiring at 01:00 is still open at 00:30 and `EXPIRED` at 01:00. Restart restores the book and its watermark. A block at or before the watermark does not create a signal. The book does not write `strategy_checkpoints`.

A sell with no observed long stays `SELL` and gains the reason `exit_without_position`. `execution_enabled` stays false. Reward/risk is `(target - entry) / (entry - stop)` only when `target > entry > stop`. The fixture 30, 20, and 10 produces 1. The net ratio subtracts one supplied cost. A missing cost leaves the net ratio NULL. A buy whose stop is not below the entry is blocked and is not stored. A price at the stop invalidates with `adverse_price`. A price at the target invalidates with `target`.

No notification is sent. Outcomes are still not written from this book.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **77 passed, 1 warning in 4.13s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Lifecycle transitions | Yes. Created, active, expired, superseded, and invalidated |
| Restart | Yes. The restored book keeps the expired signal and rejects an earlier block |
| Duplicate key | Yes. The second submit keeps the same history |
| SELL with no position | Yes. The action stays SELL and records `exit_without_position` |
| Clock expiry | Yes. The supplied clock is the only time used |
| Risk gate | Yes. A stop above the entry blocks the buy. The 30, 20, 10 ratio is 1 |

## Phase 12 — Machine learning

Status: **accepted** when Phase 13 was requested.

### What was added

`app/strategy/ml.py` is the disabled strategy. The data gate is still unmet: spot and execution prices are absent, the stored span is 208 blocks, feature rows and TAO/USD history are empty, and the sample has no future outcome horizon. `validate_config` rejects `enabled: true`. `evaluate` returns `BLOCKED` with reason `data_gate`. A feature version other than the configured schema returns `feature_version` and no score. `fit_baseline` raises `ConfigError` on every call. No coefficients are stored. The signal built from this decision stays `UNVALIDATED`, and `execution_enabled` stays false.

`chronological_split` keeps a training row only when its block is before `train_end - embargo`. With `train_end` 10, an embargo of 2, and `test_start` 10, blocks 1 and 7 are training rows and blocks 10 and 11 are test rows. Blocks 8 and 9 are in neither window. A test window that starts before `train_end` is rejected.

No model was trained. The warehouse was not refit.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **78 passed, 1 warning in 3.96s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| The data gate stays closed | Yes. Enabling the strategy raises `ConfigError` |
| A missing model does not invent a score | Yes. The decision has no factors |
| An incompatible feature version is rejected | Yes. `features-v2` blocks against schema `features-v1` |
| A future row is outside training | Yes. Block 10 is a test row, and block 8 is in neither window |
| The refusal is reproducible | Yes. Two evaluations are equal |

## Phase 13 — Performance monitoring

Status: **accepted** when Phase 14 was requested.

### What was added

`app/strategy/monitoring.py` reports signal counts, invalidations, stale rows, and the share of outcomes that are still pending. The mean gross return uses closed returns only. A closed return of 1 beside a pending return stays 1. The pending return is NULL, so it is not a loss and not a zero in the average. A net return is included only when the sample has a quote. One observed latency of 60 seconds stays 60 when the other sample has no arrival time.

Actual fill count, portfolio return, and an uncertainty interval stay NULL. Two overlapping signals do not become a portfolio return. `decision_after_outcome` returns the original decision object. An outcome revision appends a new version. The first version stays 1 when the second version is 2. The report does not write `strategy_performance`.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **79 passed, 1 warning in 3.77s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| A pending outcome is not zero | Yes. The mean stays 1 |
| A pending outcome is not a loss | Yes. It is excluded from the mean |
| Revisions are audited | Yes. The first row remains 1 |
| Outcomes are not fed into the past decision | Yes. The decision object is unchanged |
| Overlapping signals are not a portfolio return | Yes. `portfolio_return` is NULL |

## Phase 14 — API and dashboard

Status: **accepted** when Phase 15 was requested.

### What was added

GET `/v1/strategies`, `/v1/strategies/{id}/versions`, `/v1/strategy-runs`, `/v1/signals`, and the factor, outcome, and history routes read the `btss` tables. A missing `btss_registry` checkpoint returns `not_ready`. A checkpoint with no matching rows returns an empty list. `limit=1` returns `sig-a` and a cursor, and the next page returns `sig-b`. An unknown action is `invalid_argument`. A missing signal is `not_found`. A pending outcome keeps a NULL gross return. `execution_enabled` is false and `score_is_probability` is false. Timestamps are rendered in UTC. Reference price and entry quote stay separate.

GET `/btss` is the signal page. The only control is Apply filters. The page says the rows are research signals and not trading instructions. A lifecycle filter with no rows says so. An unknown action shows `invalid_argument`. POST `/btss` is rejected. The browser check used `btis_test` on `127.0.0.1:8766`, confirmed the UTC timestamp, the separate prices 20 and 19, and `UNVALIDATED`, then the server was stopped and the seed row was removed.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **80 passed, 1 warning in 4.66s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Read-only | Yes. POST `/btss` returns 405 |
| UTC | Yes. `as_of` ends with `+00:00` |
| Empty and error states | Yes. No checkpoint is `not_ready`. An empty filter names itself. An unknown action is `invalid_argument` |
| No execution control | Yes. The page has no POST and no order button |

## Phase 15 — Replay and BTBS handoff

Status: **waiting for approval**. This is the last planned BTSS phase.

### What was added

`app/strategy/replay.py` filters a context to `as_of_block` and calls the same `evaluate` function. A candle with a later block is removed. A candle without a block stays. Two replays of the two-candle clock return the same signal id and the same warm-up decision. The same candles with the clock on the third bar, close 12 against a prior high of 10, return `BUY`. The signal stays `UNVALIDATED` and `execution_enabled` is false.

`app/strategy/baselines.py` holds TAO, or buys an open Alpha lifecycle once and then holds. It does not sell, and a root lifecycle is blocked. Simple momentum remains `app/strategy/momentum.py`. `app/strategy/handoff.py` writes `manifest.json` with the statement "Not a profitability claim. Not a production approval. Portfolio accounting stays in BTBS."

No order is sent. The warehouse was not replayed, because it still has no spot closes.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **81 passed, 1 warning in 4.08s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Same code | Yes. Replay calls `evaluate` |
| Historical clock | Yes. Block 2 hides the third candle |
| No future rows | Yes. The early decision stays `warmup` |
| No order | Yes. `execution_enabled` is false |
| Handoff is not a profit claim | Yes. The manifest says so |

### Decision needed

Accept Phase 15, or ask for a change. No later BTSS phase is queued.
