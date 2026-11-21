# BTBS simulation diagnostic, 2026-11-20

Status: **Phase 01 report. Decisions recorded 2026-11-20:**

- D1: stored runtime quotes, exact size only.
- D2: sizes `[1, 10, 100, 1000]` TAO from `quotes.sizes_tao`.
- D3: spec 492 accepted through its runtime quote, with the spec 491 fee identity kept as a cross-check.
- D4: start a collection of 24 hours or more, with quotes, into `btis_test`.
- D5: no risk-free rate, so Sharpe stays NULL.
- D6: runs start from the CLI only.

**Implemented 2026-11-20 (Phases 02 to 04).** Quotes are fetched on demand by the run command at the exact decision height and size, and stored in `liquidity_estimates`. The collector needs no quote step, so D4 is a plain collection. Run 10 on `btis_test` completed. Acceptance criterion 1 was written before D1 and D3; with them, a run on the 3-hour data completes, and the failure paths are covered by tests instead. Tests are in `tests/test_btbs_runner.py`, `tests/test_btbs_quote_model.py`, and `tests/test_btbs_api.py`.

At the time of the report, no implementation file was changed. All database reads ran inside `SET TRANSACTION READ ONLY`. No chain call was made.

## Root cause

The Simulations page (`/btbs`, `app/api/btbs_page.py`) is correct. It lists `btbs.backtest_runs`, and that table is empty because **no code path writes a run**:

- No worker, script, CLI command, or API route inserts into any `btbs` table. The only writer is `tests/test_btbs_api.py`, inside a rolled-back transaction. Phase 14 deliberately registered no POST route.
- BTBS phases 01 to 15 built library pieces: preflight, replay clock, fee identity, in-memory ledger, risk, metrics, comparison, optimization, walk-forward, Monte Carlo, and multi-subnet. Each is tested on constructed fixtures. Nothing loads warehouse rows into those pieces, and nothing persists their output.

A runner alone would not fix it. Every simulated order would be rejected, because there is no verified way to price a hypothetical trade from stored data (see blocker 2).

## Findings by audit item

| # | Item | Finding |
| --- | --- | --- |
| 1 | BTBS source | `app/backtesting/` holds 2,184 lines in 22 files. Library functions only, with no orchestration module |
| 2 | Engine and entry points | `replay.clock.run_replay(sample, strategy, config, config_hash, seed=…)` is the engine. It takes an in-memory `ClockSample`. There is no `ClockSample` or `HistorySample` builder from the database anywhere in `app/` or `scripts/`. `pyproject.toml` has no `btis-backtest` command |
| 3 | Simulation tables | Schema `btbs` (migration `0005`), 13 tables. Checks: `execution_enabled = false`, `result_is_performance = false`, `fidelity_label IN ('restricted-fixture-replay', 'unverified-warehouse')`, `supported_parser` only for spec 491, order `status IN ('intent', 'rejected', 'cancelled')`, fill `quality IN ('not_observed', 'fixture')`. There is no filled order status, no quoted fill quality, no initial-capital column, and no uniqueness key on a run |
| 4 | Stored runs | `btis_test`: 0 rows in all 13 `btbs` tables. Production `btis`: schema `btbs` does not exist |
| 5 | Web app database | The research UI (port 8766, `app.api.research`) reads `BTIS_TEST_DATABASE_URL`, which is `btis_test`, because `BTIS_RESEARCH_DATABASE_URL` is unset. The warehouse API (port 8080) reads `BTIS_DATABASE_URL`, which is `btis` |
| 6 | Historical data | See the coverage table below. 3 hours on spec 492 in `btis_test`. 41 minutes on spec 491 with NULL spot and fee in `btis` |
| 7 | BTSS interfaces | `app/backtesting/adapters/btss.py` calls `point_in_time` and the strategy's `evaluate`, then maps the decision to an `OrderIntent` with `requested_size_rao=None` and `execution_enabled=False`. 12 strategies are registered in `btss.strategies`, all `RESEARCH` and `UNVALIDATED` |
| 8 | Eligibility | One BTSS pass at block 9,548,469: `buy_and_hold` gives BUY and `hold_tao` gives HOLD on 128 lifecycles. `regime` gives NO_SIGNAL. The other nine give BLOCKED, with reasons `short_history`, `missing:15m`, `missing:price_momentum`, `data_gate`, `missing:leg`, `missing:universe`, and `missing:opening_reserve`. Only the two baselines can act on current data |
| 9 | Job start and monitoring | None. `backtest_runs.status` has `planned`, `running`, `completed`, `failed`, and `cancelled`, but nothing sets it. The replay clock supports cancel and resume checkpoints in memory |
| 10 | API endpoints | GET `/v1/backtests`, `/compare`, `/{id}`, `/{id}/metrics`, `/equity`, `/trades`, `/warnings`, and `/manifest`, plus the HTML page `/btbs`. All read-only |
| 11 | Runtime versions | `SUPPORTED_SPECS = {491, 492}` for collection. BTBS accepts **491 only**: the replay clock evaluates only spec 491 steps, preflight rejects other specs, `resolve` has no 492 model, and the `parser_only_for_491` check applies. Every `btis_test` block is spec 492 |
| 12 | Missing pieces | Listed under Blockers |

### Coverage

| Series | `btis_test` | `btis` (production) |
| --- | --- | --- |
| Blocks | 902, 9,547,568 to 9,548,469, about 3 h, spec 492 | 208, 9,541,914 to 9,542,121, about 41 min, spec 491 |
| Pool rows | 116,358, all with spot, fee, and reserve | 25,671, spot 0 and fee 0 |
| Trades (`market_transactions`) | 2,185 on 104 lifecycles | 0 |
| Quality issues | 243 quarantined `fee_identity` | none recorded |
| `liquidity_estimates` (runtime quotes) | 0 | table absent |
| `tao_price_history` (TAO/USD) | 0 | 0 |
| BTAS score, regime, and correlation | `insufficient_history` (needs 24 h) | not migrated |

## Blockers

1. **No run writer.** Missing pieces: a warehouse-to-`ClockSample` loader, a run orchestrator (preflight, replay, execution, ledger, risk, metrics), persistence of orders, fills, ledger, positions, equity, metrics, warnings, and manifest, and a command to start it.
2. **No verified execution price for a simulated order.** `Spec491StakeModel` only checks the fee and needs an *observed* output, so it can replay recorded chain trades but cannot price a new one. The only documented source for a hypothetical size is the runtime quote `sim_swap_tao_for_alpha` / `sim_swap_alpha_for_tao` at the snapshot height (`MARKET_CALCULATIONS.md`, "Executable price"; impact is `tao_slippage / Q`). The constant-product and balancer equations must not be coded. `app/backtesting` must not call `sim_swap`. So quotes have to be collected by a read-only job through `app/blockchain/market.py` into `liquidity_estimates`, and the simulator reads the stored rows. Today:
   - no worker calls `quote_tao_for_alpha` or `quote_alpha_for_tao`;
   - `liquidity_estimates` has 0 rows;
   - whether archive endpoints serve `sim_swap_*` at past heights has not been tested (`RUNTIME_COMPATIBILITY.md`: "`sim_swap_*` was not called").
3. **Quote-size conflict is unresolved.** `quotes.sizes_tao` is `[1, 10, 100, 1000]` and `btas.quote_sizes_tao` is `[]`. A simulated order can fill only at a size that was quoted. Interpolating between sizes would be an invented price.
4. **Spec 492 has no BTBS execution model.** All usable data is spec 492. `RUNTIME_COMPATIBILITY.md` records that two captured spec 492 stake fees match `(gross * 33) // 65535`. It also states that this "does not add a spec 492 backtest execution model". Adding one is a decision.
5. **History is too short.** 3 hours is shorter than most strategy warm-ups and every 24h BTAS lookback. Production data cannot be used: spot and fee are NULL, and `HISTORICAL_COVERAGE.md` forbids treating them as observed. The archive backfill stores headers and pools, not events, so backfilled ranges have no trades or flows.
6. **Schema cannot hold a priced simulation.** The checks in item 3 above allow no filled order, no quoted fill quality, and no fidelity label for a quote-priced warehouse replay. There is also no key for duplicate prevention.
7. **Sharpe needs a stated risk-free rate.** `metrics.measure` leaves Sharpe and Sortino NULL when `risk_free_per_period` is None, and BTBS records that zero is not assumed. No value is configured.
8. **Dashboard scope.** The page shows only a statement, a drawdown, an order count, and collapsed tables. Strategy, subnet, and date-range filters, capital, final value, P&L, return, Sharpe, win rate, profit factor, an equity chart, and comparison are absent.

## Proposed changes (Phase 02 to 04, after approval)

1. **Quote collection (BTIS, read-only chain).** Add an analytics step or worker that calls the existing `MarketStateReader.quote_*` at stored heights for the approved sizes and stores rows through `app/analytics/liquidity.py`. First, run one read-only probe to confirm that archive endpoints answer `sim_swap_*` at a past height.
2. **Execution model `runtime-quote-v1`** in `app/backtesting/execution/`. A BUY of size Q at decision block N fills from the stored quote at height N, for exactly size Q. Fee, output, and slippage are the runtime integers. A missing quote, a size that was not quoted, or a missing height means the order is rejected with a reason. Spec 492 is gated by decision D3.
3. **Loader** `app/backtesting/warehouse.py`: builds `ClockSample` and `HistorySample` from `btis` tables for a lifecycle set and block range, using only rows with `block_number <= N`. Preflight runs before any step. A strict-mode failure stores a `failed` run with the codes as warnings.
4. **Runner** `app/backtesting/runner.py` and the CLI `btis-backtest run --strategy … --netuids … --from-block … --to-block … --capital-tao … [--database research|main]`. It runs preflight, then replay with `BtssStrategyAdapter`, then risk, execution, the ledger, and metrics, and persists inside one transaction. Status moves `running` to `completed` or `failed`. The run key is a hash of strategy version, config, dataset checksum, range, capital, and seed. A repeated key returns the existing run. A `running` run with the same key refuses.
5. **Migration `0008`.** Order status `filled`, fill quality `runtime_quote`, fidelity label `quoted-warehouse-replay`, a `run_key` unique column, and columns for initial capital, strategy, netuids, and block range. `execution_enabled = false` and `result_is_performance = false` stay.
6. **Order sizing.** The adapter keeps `requested_size_rao=None`. A sizing rule in the run config (one approved quote size per BUY) sets it, and it is recorded in the parameter snapshot.
7. **Dashboard and API.** A run list with filters, a run detail page with every metric from the mission, an inline SVG equity and drawdown curve, trades with fill quality, warnings and data limitations, and comparison through `compare.py` for runs with matching controls. Starting a run stays CLI-only. An admin-only POST is optional and needs its own approval.
8. **Data.** A continuous `btis_test` collect of at least 24 hours, plus quotes over the same range. Starting that collection is your call.

## Affected files

| File | Change |
| --- | --- |
| `app/workers/analytics.py` or new `app/workers/quotes.py`, `app/analytics/liquidity.py` | Quote collection at stored heights |
| `app/backtesting/execution/runtime_quote.py`, `execution/__init__.py` | New model and resolve entry |
| `app/backtesting/warehouse.py` (new) | Loader |
| `app/backtesting/runner.py` (new), `app/workers/backtest.py` (new), `pyproject.toml` | Runner and CLI |
| `app/database/models/btbs.py`, `migrations/versions/0008_btbs_runs.py` | Schema additions |
| `app/config/settings.py`, `config/base.yaml` | `btbs:` block: sizing, risk limits, risk-free rate, approved quote sizes |
| `app/api/btbs_page.py`, `app/api/btbs_read.py`, `app/api/app.py` | Filters, detail, chart, empty and error states |
| `tests/test_btbs_runner.py`, `tests/test_btbs_warehouse.py`, `tests/test_btbs_quote_model.py`, `tests/test_btbs_page.py` | Phase 04 tests |
| `docs/btbs/*` | Execution model, runbook, limitations, progress |

## Acceptance criteria

1. (Superseded by D1 and D3; see the status note.) On the current 3-hour `btis_test`, a run reports `failed` with the blocking codes as warnings, for example `unsupported_spec`, `short_history`, and `no_quote`. It stores no fill and no metric. The page shows that run and its reasons.
2. With 24 hours of data and quotes, a `buy_and_hold` run on chosen netuids completes. Every fill links to a `liquidity_estimates` row at its decision height. Ledger reconciliation holds after every step. TAO equity uses stored spot only.
3. Re-running the same key returns the same run id. A second identical run while one is `running` is refused.
4. Recomputing the same inputs into a fresh transaction gives identical orders, fills, equity, and metrics.
5. Adding rows above `to_block` does not change a completed run.
6. Sharpe is NULL until a risk-free rate is configured. Win rate and profit factor are NULL with zero closed trades.
7. `execution_enabled` stays false. No sign, submit, or broadcast path is added. `app/backtesting` contains no `sim_swap`, `import bittensor`, `65535`, `.execute(`, or `submit_`.
8. The safe suite passes, and production `btis` is not migrated or written.

## Decisions needed

| # | Decision | Recommendation |
| --- | --- | --- |
| D1 | Price source for simulated orders | Stored runtime `sim_swap_*` quotes, exact size only |
| D2 | Quote sizes | Yours to choose: `quotes.sizes_tao` `[1, 10, 100, 1000]` or another list for `btas.quote_sizes_tao` |
| D3 | Spec 492 execution | Accept the spec 492 runtime quote as the execution source, since the quote comes from that runtime. Keep the spec 491 fee identity as a cross-check |
| D4 | Data collection | Start a 24-hour or longer `btis_test` collect with quotes |
| D5 | Risk-free rate for Sharpe | A configured value, or leave Sharpe NULL |
| D6 | Starting runs | CLI only |
| D7 | Strategies for the first run | `buy_and_hold` and `hold_tao` baselines, then others as their gates clear |
