# BTBS progress

## Historical simulation and dashboard — 2026-11-20

Status: Phases 02 to 04 are done on `btis_test`. The `btis_test` reset and the 24-hour collection come next. Production `btis` is not migrated.

- Diagnostic and decisions: `docs/btbs/SIMULATION_DIAGNOSTIC.md`.
- Schema: migration `0008_btbs_runs` adds the run controls and results, quoted fill columns, equity block and cash, the unique `run_key`, and the specs 491 and 492 check. It is applied to `btis_test`.
- Code:
  - `app/backtesting/execution/runtime_quote.py`: the `runtime-quote-v1` model.
  - `app/backtesting/warehouse.py`: the loader and decision points.
  - `app/backtesting/runner.py`: prepare, claim, simulate, persist, and fail.
  - `app/workers/backtest.py`: the CLI and the read-only quote fetcher.
  - Settings: the `btbs:` block.
  - `app/api/btbs_page.py`, `btbs_read.py`, and `app.py`: the dashboard and API filters.
- Run 10 (`buy_and_hold`, netuid 1, blocks 9,547,568 to 9,547,868, 100 TAO, 10-TAO orders) completed. Final value is 99,980,762,630 rao and net P&L is −19,237,370 rao. Both fee identities match, the ledger reconciles, and Sharpe is NULL with the `sharpe_not_computed` warning.
- A bug was fixed during verification: net P&L was first measured from the post-buy equity point. The first equity point is now the initial capital. The runner version is part of the run key.
- Tests: `tests/test_btbs_quote_model.py` (16) and `tests/test_btbs_runner.py` (18) are new, and `tests/test_btbs_api.py` was extended. They cover missing data, unsupported spec, invalid requests, success, quote failures, retry, duplicates, accounting, costs, the API, the dashboard, reproducibility, and look-ahead. The safe suite passes.

## Phase 01 — Existing system readiness audit

Status: **accepted** when Phase 02 was requested.

### What was inspected

- `/home/nathan/Downloads/BTBS_Cursor_Prompt.md`.
- Repository `HEAD` `98f06f3`: collectors, processing, analytics, strategy, migrations `0001`–`0004`, and the BTIS, BTAS, and BTSS docs.
- Production `btis` at revision `0001_initial_schema`: 208 contiguous spec-491 blocks, 9,541,914–9,542,121, and empty derived tables.
- Test database `btis_test` at revision `0004_btss_schema`, with empty BTIS, BTAS, and BTSS tables.
- A read-only Finney probe. Live spec is **492**. Finalized height 9,544,087. Blocks 1,000, 4,920,351, 9,541,914, and 9,544,087 were returned. `SubnetTAO` is missing at block 1,000 and present at the three later heights.

No application code was added. Production was not migrated. No order was signed or sent. Pytest was not run.

### Documents

- `docs/btbs/READINESS_AUDIT.md`
- `docs/btbs/HISTORICAL_COVERAGE.md`
- `docs/btbs/DATA_CONTRACTS.md`
- `docs/btbs/KNOWN_LIMITATIONS.md`
- `docs/btbs/ROADMAP.md`
- The remaining `docs/btbs/` files record Phase 01 constraints only. They are not a design.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Inventory separates implemented code from stored data | Yes |
| Warehouse ranges were measured, not assumed | Yes |
| Archive-style reads were tried at known heights | Yes |
| Spec 492 is recorded as unsupported | Yes |
| No execution formula was coded | Yes |
| No production migration and no trading path | Yes |
| Approval to start Phase 02 | Accepted when Phase 02 was requested |

## Phase 02 — Architecture and schema

Status: **accepted** when Phase 03 was requested.

### What was added

`app/backtesting/adapters/btss.py` calls `point_in_time` and the strategy's `evaluate`. The intent keeps `requested_size_rao` empty and `execution_enabled` false. Setting execution on raises `ConfigError`. `UnconfiguredExecutionModel` rejects the intent with `no_model_configured` and leaves quantity, price, and fee empty. No swap formula was added.

`app/database/models/btbs.py` and migration `0005_btbs_schema` create schema `btbs`. A run cannot claim execution or a performance result. Spec 492 can be stored only with `supported_parser` false. An unobserved fill cannot store a quantity. A ledger row cannot carry both a debit and a credit. The schema was upgraded and downgraded on `btis_test`. Production `btis` was not migrated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **130 passed, 1 skipped, 1 warning in 9.45s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Adapter reuses `evaluate` and does not invent a size | Yes |
| Execution stays off | Yes. The column check and the intent both reject it |
| Schema is `btbs` and does not cascade from `btis.blocks` | Yes |
| Production was not migrated | Yes |
| Spec 492 stays unsupported as a parser | Yes. `supported_parser` cannot be true for 492 |
| No swap formula | Yes |
| Approval to start Phase 03 | Accepted when Phase 03 was requested |

## Phase 03 — Historical data validation

Status: **accepted** when Phase 04 was requested.

### What was added

`app/backtesting/validation/preflight.py` checks a supplied sample. Strict mode rejects missing spot, fee, reserve, direction, and unclassified stake events. Permissive mode returns those as warning codes and marks the coverage cell `withheld`. A null spot stays null. An observed fee of 0 stays 0.

Both modes reject duplicate blocks, gaps, parent mismatches, non-finalized headers, a missing or non-491 spec, reversed timestamps, reversed or duplicate event indexes, negative amounts, conflicting reserves, a pool outside its lifecycle, an unstamped candle, mixed spot and execution candles, a root trade, and a provider price conflict.

A read-only pass over production `btis` used the 208 stored blocks, 788 `StakeAdded` and `StakeRemoved` events, 129 lifecycles, and 25,671 pool rows. Permissive codes were `unclassified_stake`, `missing_spot`, and `missing_fee`. Strict mode rejected that sample with the same three codes. Block hashes were `observed`. Reserves were `observed`. No rows were written.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **152 passed, 1 skipped, 1 warning in 9.55s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| A complete fixture is accepted | Yes |
| Each corrupted fixture has one stable code | Yes |
| Strict and permissive differ only on missing evidence | Yes. A duplicate block still fails permissive mode |
| Missing values stay null | Yes |
| Production was not modified | Yes |
| Approval to start Phase 04 | Accepted when Phase 04 was requested |

## Phase 04 — Deterministic replay

Status: **accepted** when Phase 05 was requested.

### What was added

`app/backtesting/replay/clock.py` walks a sample in block order, then extrinsic index, then event index. A bar is emitted after the events of its block. During those events the bar is not on the context. A feature is visible only when its `available_at` is at or before the step time. A feature with no `available_at` stays hidden. A block that is not finalized, or whose spec is not 491, is not evaluated. A missing block becomes a gap step and gets no invented events. A sample that ends before `until_block` finishes as `partial`.

The same sample, strategy version, and config hash produce the same steps and intents. The seed is recorded and does not shuffle the clock. Cancelling after one step and resuming from the checkpoint reproduces the single pass. A config hash that does not match the strategy raises before any step. No swap is priced. Production was not read or migrated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **157 passed, 1 skipped, 1 warning in 8.06s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Order is stable when the input is shuffled | Yes |
| The open bar is hidden from events in its block | Yes. The bar step then sees one candle |
| A gap is explicit | Yes. Blocks 10 and 12 emit a gap at 11 |
| Resume matches one pass | Yes |
| No swap formula and no production write | Yes |
| Approval to start Phase 05 | Accepted when Phase 05 was requested |

## Phase 05 — Swap execution simulation

Status: **accepted** when Phase 06 was requested.

### What was added

`app/backtesting/execution/spec491.py` checks the spec 491 stake fee identity. The captured buy of `3,989,600,000` rao at rate 33 settles to fee `2,008,953` in TAO. The captured sell gross `1,214,498,135 + 611,865` settles to fee `611,865` in ALPHA. A 1 rao input at rate 33 has fee 0. The model does not compute an output from reserves, does not apply the constant-product illustration, and does not substitute 33 when the fee rate is missing. An explicit reserve of 0 is `insufficient_liquidity`. A sequence leaves the request reserves unchanged. Spec 492 does not resolve. No chain call was made. Production was not migrated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **162 passed, 1 skipped, 1 warning in 7.78s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Captured buy and sell fees match the integer identity | Yes |
| Rounding truncates | Yes. Input 1 at rate 33 has fee 0 |
| Output is not invented from reserves | Yes. Absent output stays absent |
| Spec 492 is not given a model | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 06 | Accepted when Phase 06 was requested |

## Phase 06 — Portfolio accounting

Status: **accepted** when Phase 07 was requested.

### What was added

`app/backtesting/accounting/ledger.py` posts deposits, withdrawals, buys, sells, and observed emissions as one-sided legs. `reconcile` rebuilds TAO and alpha from those legs. A rejected order adds no leg. A sell larger than the long raises `insufficient_alpha` and posts nothing. The buy debits gross TAO, fee included once. A missing spot leaves equity and unrealized P&L empty. A missing TAO/USD rate leaves USD empty. Liquidation uses a supplied spot, rounds proceeds down, and skips a lifecycle with no spot. The ledger is in memory and does not write the database.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **164 passed, 1 skipped, 1 warning in 7.71s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Balances match the legs after every posted event | Yes |
| A rejected order and an oversized sell post nothing | Yes |
| A missing spot or FX rate stays empty | Yes |
| An unobserved emission is not credited | Yes |
| No production write | Yes |
| Approval to start Phase 07 | Accepted when Phase 07 was requested |

## Phase 07 — Risk and cost modeling

Status: **accepted** when Phase 08 was requested.

### What was added

`app/backtesting/risk.py` rejects a buy that breaks a size, fee, reserve, position, concentration, drawdown, or loss rule, and it records the reason. The check does not post to the ledger. The fee cap uses the spec 491 identity at the supplied rate. A missing rate, reserve, or spot stays a rejection rather than a zero. A drawdown halt blocks a new buy and still allows a sell of an existing long. A stop or take uses the executable price. A candle high or low does not fire it. No slippage formula was added.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **166 passed, 1 skipped, 1 warning in 12.14s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| A rejected order leaves the balances unchanged | Yes |
| The reason is kept | Yes |
| A stop ignores a candle extreme | Yes |
| A missing fee rate is not replaced | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 08 | Accepted when Phase 08 was requested |

## Phase 08 — Performance analytics

Status: **accepted** when Phase 09 was requested.

### What was added

`app/backtesting/metrics.py` reports P&L, return, drawdown, and trade ratios from a supplied equity path. A zero-trade path leaves win rate, profit factor, fees, and tail loss empty. An all-loss sample has win rate 0. A flat path has volatility 0 and no Sharpe. A step that starts from negative equity drops the return path. USD return stays empty when a TAO/USD rate is missing. Annualized return stays empty when the span is shorter than the supplied year length. The risk-free rate is not assumed to be zero. Capacity stays empty. No chain call was made.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **171 passed, 1 skipped, 1 warning in 7.76s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Zero trades leave trade ratios empty | Yes |
| All losses report a win rate of 0 | Yes |
| Flat equity has volatility 0 and no Sharpe | Yes |
| Negative equity drops the return path | Yes |
| A missing FX rate leaves USD empty | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 09 | Accepted when Phase 09 was requested |

## Phase 09 — Strategy comparison

Status: **accepted** when Phase 10 was requested.

### What was added

`app/backtesting/compare.py` compares runs that share one window, vintage, subnet list, starting capital, fee rate, reserve, and execution model. A mismatch is rejected. Names stay in the order supplied, and `ranked` stays empty. A subnet with no attribution stays empty. The paired standard error stays empty for a sample shorter than two periods. Fee and reserve sensitivity stay empty when the changed control was not observed. A locked comparison requires the frozen config hash. No chain call was made, and no strategy was rerun.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **173 passed, 1 skipped, 1 warning in 8.28s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Mismatched controls are rejected | Yes |
| A higher profit does not reorder the pair | Yes |
| A missing subnet cell stays empty | Yes |
| A locked hash must match the frozen hash | Yes |
| A missing fee or reserve leaves sensitivity empty | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 10 | Accepted when Phase 10 was requested |

## Phase 10 — Parameter optimization

Status: **accepted** when Phase 11 was requested.

### What was added

`app/backtesting/optimize.py` searches a bounded grid or a seeded random draw and stops at the budget. The training view exposes rows at or before the training end. A read of later rows raises `HoldoutSealed`, and that error is not recorded as a score. Failed trials stay in the log with an empty score. The selected index is the earliest completed score. The result warns that the scores are training-window scores. No chain call was made.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **175 passed, 1 skipped, 1 warning in 10.44s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| A holdout read raises during selection | Yes |
| The selected score uses training rows only | Yes |
| Failures stay in the trial log | Yes |
| An unbounded axis is rejected | Yes |
| The same seed repeats a random draw | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 11 | Accepted when Phase 11 was requested |

## Phase 11 — Walk-forward validation

Status: **accepted** when Phase 12 was requested.

### What was added

`app/backtesting/walk.py` builds expanding and rolling folds. A training row whose block or label end reaches the test segment is purged, and `require_past` raises if that row remains. The selector runs before the test scorer, and the stored parameters are the ones from that call. Validation and embargo rows stay out of the selector. Test segments do not share a block. Out-of-sample equity adds each test P&L to the supplied capital. A missing test P&L leaves the equity empty. No chain call was made.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **177 passed, 1 skipped, 1 warning in 8.36s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| A label that reaches the test is purged | Yes |
| A future row in training raises | Yes |
| Validation stays out of the selector | Yes |
| Out-of-sample equity adds each test P&L once | Yes |
| A missing test P&L leaves equity empty | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 12 | Accepted when Phase 12 was requested |

## Phase 12 — Monte Carlo analysis

Status: **accepted** when Phase 13 was requested.

### What was added

`app/backtesting/montecarlo.py` reorders a supplied trade sample with a seed, or draws contiguous blocks. The summary reports drawdown, ending TAO, return, and a ruin count for those paths. The order statistic is a description of the reshuffle. The note records that reordering drops pool dependence. A missing extra fee or a missing reserve leaves the stressed ending empty. A notional above the supplied reserve leaves it empty too. No chain call was made.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **179 passed, 1 skipped, 1 warning in 7.87s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| A hand-run path matches the drawdown and the ruin count | Yes |
| The same seed repeats the shuffle | Yes |
| A missing fee or reserve leaves the stressed ending empty | Yes |
| The note describes the reshuffle | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 13 | Accepted when Phase 13 was requested |

## Phase 13 — Multi-subnet simulation

Status: **accepted** when Phase 14 was requested.

### What was added

`app/backtesting/multisubnet.py` spends one TAO balance across lifecycle windows in block order. A second spend that asks for TAO already taken is rejected and posts nothing. A closed lifecycle stays closed, and the same netuid can open later under a new lifecycle id. Two open windows for one netuid on the same block are rejected. A rotation sells for observed TAO and buys the destination only when that alpha was observed. A missing TAO output leaves both alpha balances unchanged. Correlation and concentration stay empty when the sample is too short or a notional is missing. No chain call was made.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **181 passed, 1 skipped, 1 warning in 9.31s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Two strategies cannot spend the same TAO | Yes |
| A reused netuid trades on the new lifecycle id | Yes |
| A rotation without observed TAO leaves alpha in place | Yes |
| A missing reserve leaves the spend unposted | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 14 | Accepted when Phase 14 was requested |

## Phase 14 — API and dashboard

Status: **accepted** when Phase 15 was requested.

### What was added

`app.api.app.create_app` reads schema `btbs` on GET `/v1/backtests` and the metrics, equity, trades, warnings, manifest, and compare routes. POST is not registered. List results use an `id` cursor. Compare keeps the requested order and leaves `ranked` empty. `/btbs` shows the stored statement, equity, drawdown, warnings, and trials, and it has no control that starts a run. A missing equity point leaves the drawdown empty. No chain call was made, and production was not migrated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **182 passed, 1 skipped, 1 warning in 8.04s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| The routes read stored runs | Yes |
| POST is not registered | Yes |
| Compare leaves `ranked` empty | Yes |
| The page labels the rows as simulations | Yes |
| A rejected trade keeps its reason | Yes |
| No production write and no chain call | Yes |
| Approval to start Phase 15 | Accepted when Phase 15 was requested |

## Phase 15 — Integration and hardening

Status: **accepted**.

### What was added

`tests/test_btbs_e2e.py` walks one fixture from an unconfigured intent through the captured spec 491 fee, a reconciled ledger, a risk rejection that posts nothing, a shared-capital spend, a future-label rejection, and a sealed holdout. It checks that the API module does not register POST for the backtest routes. `docs/btbs/RUNBOOK.md` records how to run the suite, and the architecture, testing, and security notes now match that path. No chain call was made, and production was not migrated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **183 passed, 1 skipped, 1 warning in 8.03s**. No failures. The skip is the live chain test. The warning is the existing Starlette note that `httpx2` is not installed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| One fixture path connects fee, ledger, risk, shared capital, leakage, and the sealed holdout | Yes |
| The API module does not register POST for the backtest routes | Yes |
| The runbook names the suite command and the warehouse block | Yes |
| The warehouse was not remeasured and was not migrated | Yes |
| No production write and no chain call | Yes |
| Acceptance of Phase 15 | Accepted |

### Decision

Phase 15 is accepted. BTBS phases 01 through 15 are complete for the fixture path in `docs/btbs/RUNBOOK.md`. The warehouse spot and fee columns remain NULL, so this is not evidence of profit. BTRS stays unstarted.
