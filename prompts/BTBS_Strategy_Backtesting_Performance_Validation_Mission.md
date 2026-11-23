# Mission 06 — BTBS Strategy Backtesting and Performance Validation

**Status:** Development specification; not evidence of implementation or profitability  
**Project:** Bittensor TAO ↔ Alpha research platform  
**Safety boundary:** Research and simulation only; `execution_enabled=false`

## 1. Mission objective

Integrate versioned, point-in-time BTSS strategy signals with the existing BTBS historical simulation system. Replay verified historical Bittensor market states, simulate TAO ↔ Alpha transactions with runtime-appropriate mechanics, measure net performance and risk, and persist reproducible results for the Simulations dashboard.

**Important prerequisite:** The latest BTSS screenshot showed `not_ready: No strategy checkpoint`. First verify that BTSS can produce legitimate historical signals. Do not manufacture signals or checkpoints to unblock BTBS.

## 2. Existing systems and integration boundaries

| System | Responsibility | Required input to BTBS |
|---|---|---|
| BTIS | Blockchain collection and historical backfill | Finalized block provenance, timestamps, pool state, verified transaction/event data |
| BTAS | Analytics and market features | Point-in-time features, coverage and freshness metadata |
| BTSS | Strategy evaluation | Versioned signals, parameters, evidence, timestamps, validity windows |
| BTBS | Historical simulation | Execution model, portfolio ledger, performance reports |

Inspect the actual repository before assuming any table, API, worker, or command exists. Reuse existing modules rather than duplicating them.

## 3. Phase 01 — Readiness and root-cause audit (audit only)

1. Inspect BTIS, BTAS, BTSS, and BTBS source code, tests, migrations, documentation, and existing architecture rules.
2. Determine the actual strategy worker entry point, whether it has run, and why the Signals page previously reported no strategy checkpoint.
3. Verify whether historical BTSS signals exist, and whether each has an as-of time, version, input lineage, and validity state.
4. Inspect historical data coverage, missing blocks/buckets, subnet lifecycle changes, runtime versions, and archived metadata.
5. Inspect existing backtesting engine, CLI/API entry points, PostgreSQL tables, simulation status transitions, and Simulations-page query path.
6. Verify database isolation: confirm the exact configured database for each worker and the research API without exposing credentials.
7. Identify any existing swap execution model, fees, portfolio accounting, risk limits, and benchmarks.
8. Produce a dependency map, gap analysis, proposed fixes, affected **actual** files, mathematics requiring approval, and measurable acceptance criteria.
9. **Do not change implementation or configuration in Phase 01. Wait for approval.**

## 4. Phase 02 — Historical replay and signal integration (after approval)

- Define a deterministic event ordering: finalized block number, extrinsic/event index, and stable tie-breaker.
- Enforce that features and signals were available **before** the simulated decision; distinguish event time, observed time, and ingestion time.
- Enforce strategy-version and parameter immutability per run.
- Reject missing, stale, incompatible, or unverifiable critical inputs rather than substituting zero.
- Replay historical subnet registrations/deregistrations and runtime transitions correctly.
- Record data coverage, excluded periods, and the reason for every skipped trade.
- Make jobs idempotent and restartable without duplicating ledger entries.

## 5. Phase 03 — TAO ↔ Alpha execution and accounting (after approval)

Implement or validate historical execution using the protocol rules applicable at each block. A constant-product AMM formula is **only** acceptable where authoritative evidence shows it applied to that execution path and runtime. Account for:

- Available TAO/Alpha pool reserves, applicable fees, transaction constraints, price impact, and slippage.
- Historical order timing, block inclusion assumptions, and adverse execution uncertainty.
- Failed/rejected simulated orders, insufficient balances, and liquidity limits.
- Correct token units and precision; use exact decimal/integer representations for accounting.
- Conservation and reconciliation of TAO, Alpha positions, fees, and realized/unrealized P&L.
- Mark-to-market valuation using a documented, time-aligned price convention.

**Illustrative math only, not a universal Bittensor execution rule:** for a fee-free constant-product pool with TAO reserve `T`, Alpha reserve `A`, and TAO input `x`, estimated Alpha output is `A*x/(T+x)`. Verify the actual historical protocol before use.

## 6. Phase 04 — Performance and statistical validation (after approval)

Report definitions, units, sample sizes, confidence limitations, and implementation tests for:

| Metric | Definition / requirement |
|---|---|
| Net return | `(final_equity - initial_equity) / initial_equity`, including modeled costs |
| Max drawdown | Maximum decline from historical equity peak to subsequent trough |
| Sharpe ratio | Excess-return mean divided by return standard deviation, annualized only with defensible frequency assumptions |
| Sortino ratio | Excess-return mean divided by downside deviation; specify target and convention |
| Win rate | Profitable closed trades divided by all eligible closed trades |
| Profit factor | Gross gains divided by absolute gross losses; define zero-loss handling |
| Turnover | Traded notional relative to chosen portfolio equity denominator |
| Benchmark | Explicit buy-and-hold TAO and/or defensible subnet baseline over the same dates |

Also report trade count, exposure, gross and net P&L, fees, slippage, worst trade, and periods without reliable coverage. Do not display undefined metrics as zero.

## 7. Phase 05 — Robustness research (after approval)

- Strict train/validation/test chronological splits and purging/embargo where signals overlap.
- Walk-forward optimization with no leakage of test results into parameter selection.
- Sensitivity to fee assumptions, execution delay, price impact, and liquidity.
- Subnet-by-subnet and regime-by-regime breakdowns, including delisted historical subnets.
- Monte Carlo/bootstrap uncertainty with documented dependence assumptions; do not claim it predicts future returns.
- Compare to simple baselines and report multiple-testing/selection bias limitations.

## 8. Phase 06 — PostgreSQL, API, and dashboard (after approval)

Reuse existing schemas where possible. A persisted run must capture: run ID, strategy ID/version, parameter hash, dataset and code version, date range, subnet universe, initial capital, runtime compatibility, fee/execution assumptions, seed if applicable, run state, errors, and timestamps. Preserve detailed trade ledger, equity series, coverage diagnostics, and metric provenance.

The Simulations page should offer run history, strategy/subnet/date filters, status, performance summary, equity and drawdown curves, costs, trade ledger, assumptions, and explicit `no_runs`, `insufficient_data`, `failed`, and `completed_no_trades` states. No mock results in production-facing views.

## 9. Testing and acceptance criteria

The following are proposed gates; confirm feasibility and exact test locations during the audit.

1. **Readiness:** Missing BTSS strategy checkpoints prevent dependent backtests with an explicit reason; no fake checkpoint creation.
2. **Point-in-time:** Synthetic fixtures that include future features are rejected; leakage regression tests pass.
3. **Determinism:** Two runs with identical inputs, code version, configuration, and seed produce identical ledger and metrics.
4. **Accounting:** Every simulated fill reconciles holdings and fees within a documented precision tolerance.
5. **Runtime safety:** Unknown historical runtime specifications fail closed; known ones use verified semantics.
6. **Data quality:** Missing intervals, lifecycle changes, and withheld events are represented explicitly.
7. **Execution costs:** Fee and slippage sensitivity tests match independently computed reference examples.
8. **Persistence:** Interrupted/retried runs do not duplicate trades; completed runs remain queryable after restart.
9. **Dashboard:** Empty, failed, incomplete, and completed states render accurately and access controls remain intact.
10. **Regression:** All relevant existing tests pass, with any skipped tests and their reasons reported.
11. **Isolation:** No production database writes, no systemd installation, no `sudo`, no live collection changes without approval.
12. **Trading safety:** `execution_enabled=false` remains enforced and no wallet signing or real transaction submission is introduced.

## 10. Required audit report format

For **each** issue, provide:

| Field | Required detail |
|---|---|
| Symptom | Exact error, observed behavior, and reproducible command |
| Root cause | Evidence from code, database, logs, and tests; label hypotheses clearly |
| Proposed solution | Preferred approach, alternatives, tradeoffs, migration implications |
| Affected files | Verified repository paths and change purpose |
| Mathematical method | Formula, inputs, units, thresholds, assumptions, edge cases |
| Acceptance criteria | Objective test, expected result, and failure condition |
| Risk | Data integrity, compatibility, performance, and deployment impact |

Conclude with an ordered implementation plan, commands for safe **read-only** validation, outstanding approvals, and explicit blockers.

## 11. Cursor Agent prompt — paste into Cursor

> Act as a senior quantitative trading engineer, Bittensor blockchain specialist, Python software architect, and PostgreSQL engineer.
>
> Read this Markdown document as the master specification for Mission 06 — BTBS Strategy Backtesting and Performance Validation.
>
> Begin with **Phase 01 only**. Inspect the actual BTIS, BTAS, BTSS, and BTBS repository, database configuration, tests, and docs. Confirm whether legitimate historical BTSS signals exist; the last observed Signals page said `No strategy checkpoint`. Diagnose why the Simulations page previously displayed `No stored runs` without assuming the engine is broken.
>
> Report each root cause, supporting evidence, proposed solution, verified affected files, mathematical methods, and measurable acceptance criteria. Distinguish confirmed findings from hypotheses. Preserve all existing development principles and tests.
>
> **Do not modify code or configuration, run write-capable jobs, install services, use sudo, change production data, fabricate signals/results/checkpoints, bypass runtime checks, or enable live trading. Keep `execution_enabled=false`.**
>
> Stop after the diagnostic audit and wait for my approval before Phase 02.

## 12. Exit condition and following mission

Mission 06 is complete only when independently validated historical data and BTSS signals produce deterministic, cost-aware, auditable BTBS results with passing tests and an accurate Simulations dashboard. Historical profitability is not a guarantee of future returns.

**Following proposed mission:** BTRS Risk Management Integration, then paper trading before any separate decision about live execution.
