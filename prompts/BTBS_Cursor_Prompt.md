# Mission 04 — Bittensor Trading Backtesting System (BTBS)

> **Cursor master specification** · Version 1.0 · 2026-11-19  
> **Status:** Proposed design; not an assertion that BTIS, BTAS, or BTSS are implemented or that historical data is available.

## 1. Mission and objective

Act as a senior quantitative research engineer, Bittensor protocol engineer, Python architect, PostgreSQL engineer, and test engineer. Design and incrementally implement **BTBS**, a deterministic, reproducible, event-driven historical backtesting platform for TAO ↔ Alpha strategies produced by BTSS, using data from BTIS and features from BTAS.

**Central research question:** Would a strategy have performed acceptably *after* realistic historical execution constraints, costs, liquidity, and risk, on data it could actually have known at the time?

BTBS is a **research and simulation system only**. Do not implement wallet signing, key management, transaction submission, or real-money execution. Do not describe hypothetical or backtested returns as guaranteed profits.

## 2. Mandatory first action: repository audit

Before changing code, inspect the actual repository. Identify the existing modules, architecture rules, Python and database versions, migrations, schemas, API contracts, test conventions, and documentation for BTIS, BTAS, and BTSS. Determine which systems are operational versus merely specified. Do not assume any module exists.

Create `docs/btbs/READINESS_AUDIT.md` with:

- Repository inventory and dependency graph.
- Existing data tables and actual time ranges, per subnet and source.
- Completeness and accuracy of blocks, extrinsics, events, pool states, transactions, candles, and features.
- Availability of archived chain state and verified historical runtime metadata.
- Existing strategy interface and signal timestamp semantics.
- Gaps, risks, blocking dependencies, and safe fallbacks.
- Proposed reuse vs. new components, with explicit rationale.

If the data or interfaces required for faithful replay do not exist, report the blocker and propose a restricted, clearly labeled model; never invent observations or silently downgrade fidelity.

## 3. Engineering stack and principles

Target Ubuntu 22.04, Python 3.10+ (respect existing project constraints), PostgreSQL, SQLAlchemy 2.x, Alembic, Pydantic, pytest, pandas/NumPy, and FastAPI only where compatible with the current repository. Pin and document dependencies. Use `Decimal` or integer base units for accounting; avoid binary floating-point for authoritative balances and monetary transfers.

Follow Clean Architecture, SOLID, modular interfaces, type hints, explicit dependency injection, structured logs, configuration validation, UTC timestamps, idempotent writes, immutable run manifests, and least-privilege database roles. No destructive migrations or system-wide installs without approval. Never overwrite original BTIS/BTAS/BTSS datasets.

## 4. Integration contracts

### BTIS input

Use verified historical blocks, chain events, pool snapshots, subnet lifecycle records, price observations, and transaction records. Record network, chain ID/genesis hash, netuid and stable subnet identity where netuid reuse is possible, block height/hash, event position, UTC timestamps, source, ingestion time, and validity flags.

### BTAS input

Use point-in-time market features, capital flows, volatility, liquidity, and regimes. Each feature must have `event_time`, `available_at`, version, source, and applicable historical market identity. No feature is visible before its actual availability.

### BTSS input

Provide a versioned strategy interface that consumes an immutable historical context and returns a target action or order intent, including signal ID, strategy version, time, subnet, direction, requested size, and explanation. Reuse existing BTSS strategy code through adapters rather than copying it.

### BTBS output

Persist immutable run metadata, simulated orders, fills, positions, balances, equity curves, trade logs, metrics, warnings, validation reports, and data lineage. Publish results via a read-only API; export CSV, Parquet, and JSON where practical.

## 5. Core architecture

```text
BTIS historical observations ──┐
BTAS point-in-time features ────┼─> Data validation + replay clock
BTSS versioned strategies ──────┘                │
                                                ▼
                                    Event-driven strategy runner
                                                │
                                          Order intent
                                                │
                                    Historical execution model
                                                │
                                   Fill / rejection / cost detail
                                                │
                                     Portfolio accounting ledger
                                                │
                              Performance, validation, diagnostics
                                                │
                                  PostgreSQL + reports + API
```

Keep the replay engine independent of data source adapters, strategy implementations, execution pricing, and persistence. Support one-subnet and multi-subnet simulations with a single chronological clock.

## 6. Module 01 — Historical data validation

Implement preflight checks for:

- Missing and duplicate blocks, events, trades, pool states, and candles.
- Conflicting timestamps, reversed event order, non-finalized or reorged records.
- Missing chain/runtime metadata, invalid amounts, reserve discontinuities, and unsupported subnet lifecycle periods.
- Missing trade directions, uncertain fees, stale observations, and incomplete wallet-level movements.
- Price series constructed from observations versus actual executed trades.
- Provider conflicts and incomplete historical archive coverage.

Generate a machine-readable coverage matrix by subnet, time range, data field, source, and fidelity grade. Define strict and permissive modes. Strict mode fails when mandatory evidence is missing; permissive mode may use explicitly disclosed approximations with warnings and confidence flags. Never convert missing values into zeros.

**Acceptance:** Preflight deterministically accepts complete fixtures and rejects intentionally corrupted fixtures with specific error codes.

## 7. Module 02 — Historical replay engine

Build a deterministic replay clock with stable ordering by block, extrinsic index, event index, and timestamp where applicable. Distinguish event time, observed time, and data availability time. Reconstruct subnet registrations, removals, state changes, and historical runtime upgrades. Ensure strategies can access only finalized historical state and features available at the replay point. Handle partial historical days and gaps explicitly.

Support event-driven and bar-driven strategies without pretending OHLC bars reveal intra-bar execution paths. Document intrabar assumptions and disallow same-bar look-ahead. Add replay checkpoints, bounded-memory streaming, cancellation, and progress reporting.

**Acceptance:** Same input snapshots + seed + strategy version + configuration produce identical ordered events and outputs.

## 8. Module 03 — Strategy runner

Define interfaces such as:

```python
class Strategy(Protocol):
    def on_event(self, context: HistoricalContext) -> list[OrderIntent]: ...

class ExecutionModel(Protocol):
    def simulate(self, intent: OrderIntent, state: MarketState) -> ExecutionResult: ...
```

Adapt to existing repository conventions. Track warm-up periods, strategy initialization, parameter schemas, signal generation, position changes, cooldowns, and strategy shutdown. Disallow access to future bars, future fills, or full-dataset statistics computed with future information.

**Acceptance:** A deliberately leaky strategy is rejected or fails a point-in-time guard test.

## 9. Module 04 — Runtime-aware TAO ↔ Alpha swap simulation

This module is critical. **Before coding formulas, verify the official Bittensor documentation, SDK behavior, runtime source/metadata, and historical changes for the precise block ranges being replayed.** Do not assume one AMM model is valid for every period, subnet, or staking path.

Create a pluggable execution-model registry keyed by network, runtime version, operation type, and applicable block range. Model the appropriate historical swap/stake mechanism, protocol fees, rounding, minimum amounts, pool reserve updates, extrinsic fees, transaction validity, and observed state transitions. Distinguish spot price, average fill price, marginal price, realized price impact, and external slippage.

For a **fee-free constant-product pool only where verified applicable**, an illustrative TAO-to-Alpha output is:

\[
\Delta\alpha = \frac{A\,\Delta\tau}{T+\Delta\tau}
\]

where `A` and `T` are Alpha and TAO reserves and `Δτ` is TAO input. This is **not** a universal Bittensor execution formula. Use exact integer arithmetic and chain rounding behavior when reproducing protocol operations; never use this educational equation as an unverified implementation.

Implement both directions, explicit insufficient-liquidity rejection, trade-size-dependent impact, and deterministic sequencing of multiple simulated orders against the same pool. Define whether a fill is immediate, delayed, or placed at the next available block. If historical transaction ordering or exact chain state is unavailable, label simulated fills as estimates.

**Acceptance:** Compare execution results against independently verified historical chain examples across applicable runtime versions, including edge cases and rounding.

## 10. Module 05 — Transaction cost model

Account for protocol fees, network fees, estimated slippage, price impact, and any explicitly justified operational assumptions. Never double-count price impact as both an AMM fill adjustment and a separate cost. Support conservative, base, and optimistic sensitivity scenarios with parameter provenance. Fees may be charged in different assets; book each cost in the correct currency.

**Acceptance:** Fee accounting reconciles exactly with portfolio balance deltas on test fixtures.

## 11. Module 06 — Portfolio accounting

Implement a double-entry-style or otherwise fully reconcilable simulated ledger. Track TAO, Alpha per subnet, cash-equivalent valuation where supported, open positions, realized/unrealized P&L, and total equity. Support deposits, withdrawals (if explicitly configured), partial fills, rejected orders, position reversals, and end-of-test liquidation assumptions. Separate performance in TAO from performance in USD and explain FX conversion and missing FX observations.

Define treatment of emissions, staking rewards, and protocol-related changes based on actual ownership and historical eligibility, not inferred free returns. Use explicit mark-to-market policy, conservative liquidation valuation, and treatment of illiquid holdings.

**Acceptance:** Ledger conservation invariants and reconciliation tests pass for every simulated event.

## 12. Module 07 — Risk simulation

Simulate position-size caps, portfolio exposure, per-subnet concentration, liquidity limits, drawdown halts, loss limits, maximum concurrent positions, and order-size constraints. Stop-loss and take-profit rules must use executable prices and realistic timing, not idealized candle extremes. Reject orders violating configured constraints and preserve reasons.

**Acceptance:** Risk-rule fixtures reject disallowed orders without altering balances.

## 13. Module 08 — Performance analytics

Compute and clearly define:

- Gross and net P&L, TAO return, USD return where FX coverage permits.
- Total return, annualized return only when duration and assumptions justify it.
- Maximum drawdown, drawdown duration, recovery time.
- Volatility, Sharpe, Sortino, Calmar, and benchmark-relative metrics when meaningful.
- Win rate, profit factor, average win/loss, expectancy, turnover, exposure, holding period.
- Transaction costs, realized price impact, rejected orders, and capacity estimates.
- Per-subnet and per-strategy attribution, concentration, and tail losses.

Specify return sampling, risk-free-rate convention, annualization factor, valuation currency, and treatment of zero-trade or short-run samples. Use null/not-applicable rather than fake zeros for undefined metrics. Compare against buy-and-hold TAO, cash-in-TAO, and appropriate subnet benchmarks with aligned periods and equivalent cost assumptions.

**Acceptance:** Unit tests reproduce manually verified metrics, including zero trades, all losses, flat equity, and negative equity edge cases.

## 14. Module 09 — Strategy comparison

Run strategies on identical date ranges, data vintages, subnet universes, initial capital, costs, and execution models. Provide paired comparisons, per-regime and per-subnet breakdowns, sensitivity to fees and liquidity, and statistical uncertainty. Do not rank strategies solely by historical net profit. Clearly separate exploratory comparisons from locked out-of-sample evaluations.

## 15. Module 10 — Parameter optimization

Support grid search, random search, and optional advanced optimizers behind interfaces. Enforce bounded search spaces, reproducible random seeds, resource budgets, and audit logs. Never optimize using final holdout data. Track the number of trials and warn about multiple-testing/selection bias. Save all trials, including failures, rather than only winners.

**Acceptance:** An optimizer cannot read holdout results during parameter selection.

## 16. Module 11 — Walk-forward and out-of-sample validation

Implement chronological train/validation/test splits with configurable rolling or expanding windows. Add embargo/purge rules when feature labels or holding periods overlap boundaries. Freeze strategy parameters before each test segment; prevent tuning on its results. Aggregate out-of-sample equity without resetting or duplicating capital. Store each fold's boundaries, parameters, source versions, and metrics.

**Acceptance:** A time-leakage test fails if future data enters training or signal calculation.

## 17. Module 12 — Monte Carlo and uncertainty

Provide seeded trade-order reshuffling or block bootstrap where justified, plus execution-cost and liquidity stress scenarios. Explicitly document assumptions and temporal dependence limitations. Report distributions of drawdown, returns, ruin scenarios, and sensitivity; do not interpret bootstrap intervals as guaranteed future outcomes.

## 18. Module 13 — Multi-subnet backtesting

Simulate simultaneous exposure across subnet markets with shared TAO capital and a unified event clock. Prevent double-spending, conflicting orders, and impossible concurrent fills. Track changing subnet availability, netuid reuse, liquidity constraints, concentration, correlations, and cross-subnet rotation costs. Model two-step Alpha → TAO → Alpha transitions and fees where appropriate; never assume a direct Alpha-to-Alpha market exists.

**Acceptance:** Multiple strategies cannot allocate the same available TAO twice.

## 19. Module 14 — Results database and reproducibility

Propose (adapt names to existing conventions):

- `backtest_runs`: run ID, status, started/completed timestamps, config hash, code commit, seed.
- `backtest_data_manifests`: source IDs, dataset versions, coverage, block ranges, checksums.
- `backtest_strategy_versions`: strategy IDs, version, parameter snapshot.
- `backtest_orders`: intent, timestamps, status, rejection reason.
- `backtest_fills`: fill quantities, prices, fees, pool state references.
- `backtest_ledger_entries`: asset, debit/credit, event reference.
- `backtest_positions`: position lifecycle and P&L.
- `backtest_equity_points`: timestamp, valuations, net equity.
- `backtest_metrics`: metric definition/version/value and applicability.
- `backtest_validation_folds`: train/validation/test boundaries and results.
- `backtest_optimization_trials`: all tested configurations and outcomes.
- `backtest_warnings`: data gaps, unsupported models, approximations.
- `backtest_artifacts`: immutable report and export references.

Use proper PK/FK, indexes, constraints, `NUMERIC`/integer accounting fields, migrations, and immutable completed runs. Record network/genesis hash, subnet identity, runtime version, fee-model version, pricing model, time-zone policy, valuation rules, data cutoff, Git commit, environment/dependency lock, and deterministic seed.

**Acceptance:** A stored run can be reproduced and compared using a manifest; differing data/code/model versions are detectable.

## 20. Module 15 — API, dashboard, and reporting

Add read-only endpoints consistent with existing FastAPI architecture:

```text
GET /api/v1/backtests
GET /api/v1/backtests/{run_id}
GET /api/v1/backtests/{run_id}/metrics
GET /api/v1/backtests/{run_id}/equity
GET /api/v1/backtests/{run_id}/trades
GET /api/v1/backtests/{run_id}/warnings
GET /api/v1/backtests/{run_id}/manifest
GET /api/v1/backtests/compare
```

Use pagination, date filters, sorting, strict schemas, and authentication where exposed beyond localhost. For initiating jobs, use a separately authorized job interface with rate limits; no real trade endpoints. Dashboard views should include equity curve, drawdown, underwater chart, trade distribution, per-subnet attribution, benchmark comparison, cost breakdown, coverage warnings, walk-forward results, and parameter stability. Clearly label simulations and assumptions.

## 21. Suggested repository structure

Adapt to existing project rather than creating a duplicate application:

```text
app/
  backtesting/
    domain/             # immutable events, orders, fills, positions
    interfaces/         # strategy, market data, execution, storage
    adapters/           # BTIS / BTAS / BTSS adapters
    replay/             # deterministic clock and event ordering
    execution/          # runtime-specific protocol simulation
    accounting/         # balances, ledger, valuation
    risk/               # pre-trade simulation controls
    metrics/            # performance and attribution
    optimization/       # parameter search
    validation/         # walk-forward and holdouts
    monte_carlo/        # uncertainty and stress tests
    reporting/          # reports and exports
    persistence/        # repositories and models
    api/                # read-only endpoints
  ...existing modules...
migrations/
tests/backtesting/
docs/btbs/
config/backtesting/
```

## 22. Operational and security requirements

- Read-only blockchain data access; no coldkeys/hotkeys, seed phrases, or private keys.
- No live trading, order broadcasting, wallet signing, or real capital transfers.
- Keep historical replay offline-capable when datasets are locally available.
- Never fetch current data during a supposedly frozen historical simulation unless the request is explicitly a separate data-import step.
- Bounded CPU/memory, resumable jobs, cancellation, timeouts, and job isolation.
- No plaintext credentials in logs or repository.
- Versioned configuration, least-privilege database access, safe migrations, and backup plan.
- Structured logs with run IDs; explicit failure status and diagnostics.

## 23. Test strategy

Create pytest suites for:

1. Event ordering, duplicate suppression, missing blocks, and restart determinism.
2. Point-in-time feature availability and look-ahead attacks.
3. Runtime-specific swap formulas, exact rounding, both directions, and insufficient liquidity.
4. Fee and price-impact accounting without double counting.
5. Ledger invariants, partial fills, rejection, and end-of-test valuation.
6. Risk constraints, drawdown halts, and capital availability.
7. Metrics with manually computed gold-standard examples.
8. Multi-subnet rotation and shared capital.
9. Walk-forward split boundaries and leakage protection.
10. Optimizer reproducibility and holdout isolation.
11. API validation, permissions, and pagination.
12. End-to-end replay from frozen fixtures, including a verified historical chain example if available.

Use property-based tests where valuable. Mock RPC/provider failures. Tests must never broadcast transactions. Produce actual test command output; never claim tests passed without running them.

## 24. Fifteen-phase delivery plan

| Phase | Scope | Deliverable / exit gate |
|---|---|---|
| 01 | BTIS/BTAS/BTSS readiness audit | Verified inventory, gaps, data coverage, risks |
| 02 | Architecture and schema | Approved design, interfaces, migrations plan |
| 03 | Historical data validation | Coverage reports, corruption fixtures |
| 04 | Deterministic replay | Stable chronological replay and checkpoint tests |
| 05 | Swap execution simulation | Verified runtime-specific model tests |
| 06 | Portfolio accounting | Reconciled ledger and valuation tests |
| 07 | Risk and cost modeling | Order rejection and cost sensitivity tests |
| 08 | Performance analytics | Verified metrics and benchmark comparisons |
| 09 | Strategy comparison | Fair paired comparisons and attribution |
| 10 | Parameter optimization | Reproducible trials, no holdout access |
| 11 | Walk-forward validation | Leakage-free out-of-sample folds |
| 12 | Monte Carlo analysis | Seeded scenarios and uncertainty reports |
| 13 | Multi-subnet simulation | Shared-capital and rotation tests |
| 14 | API and dashboard | Read-only endpoints and labeled reports |
| 15 | Integration and hardening | End-to-end tests, documentation, operational runbook |

**Do one phase at a time.** For each phase: inspect existing code; write a short plan; implement minimal compatible changes; add tests; run them; update documentation; summarize changed files, actual test results, unresolved issues, and acceptance criteria. Stop and request approval before the next phase.

## 25. Required documentation

Create/update:

```text
docs/btbs/READINESS_AUDIT.md
docs/btbs/REQUIREMENTS.md
docs/btbs/ARCHITECTURE.md
docs/btbs/DATA_CONTRACTS.md
docs/btbs/HISTORICAL_COVERAGE.md
docs/btbs/EXECUTION_MODELS.md
docs/btbs/ACCOUNTING.md
docs/btbs/METRICS.md
docs/btbs/VALIDATION.md
docs/btbs/DATABASE.md
docs/btbs/API.md
docs/btbs/TESTING.md
docs/btbs/SECURITY.md
docs/btbs/ROADMAP.md
docs/btbs/PROGRESS.md
docs/btbs/KNOWN_LIMITATIONS.md
```

Keep docs synchronized with verified implementation, not aspirations.

## 26. Definition of done

BTBS is ready for subsequent risk and paper-trading work only when:

- Data coverage and fidelity are explicitly reported.
- Replay is deterministic and point-in-time correct.
- Historical execution models are validated for supported runtime versions.
- Fees, price impact, and ledger accounting reconcile.
- Strategies run without access to future information.
- Out-of-sample and walk-forward evaluation are supported.
- Metrics and warnings are reproducible and queryable.
- Tests pass on the actual environment and limitations are disclosed.
- No signing or live execution functionality exists in BTBS.

## 27. First Cursor Agent instruction — execute Phase 01 only

```text
Read @BTBS_Cursor_Prompt.md as the master specification for Mission 04.

Inspect the existing repository, architecture docs, database migrations,
BTIS collectors, BTAS feature pipelines, and BTSS strategy interfaces.
Determine what is actually implemented and what is only planned.

Verify official Bittensor runtime/SDK interfaces and historical data
availability before proposing execution formulas.

Complete Phase 01 only: BTIS/BTAS/BTSS Readiness Audit.
Produce docs/btbs/READINESS_AUDIT.md, a dependency/coverage matrix,
identified blockers, a reuse plan, and Phase 02 acceptance criteria.

Do not alter production data, introduce signing, broadcast trades,
perform destructive migrations, or implement subsequent phases.
Report exactly what you inspected and what remains unverified.
Wait for my approval before proceeding.
```

## 28. Reusable phase prompt

```text
Implement Phase [NUMBER] — [PHASE NAME] of @BTBS_Cursor_Prompt.md.
Review the completed phase documents and existing code first.
Preserve BTIS, BTAS, and BTSS contracts and reuse existing modules.
Verify protocol-dependent assumptions and document limitations.
Implement only this phase with appropriate migrations, tests, and docs.
Run relevant tests; report actual results and changed files.
Update docs/btbs/PROGRESS.md and stop for approval.
```

---

**Next planned mission:** Mission 05 — BTRS (Bittensor Trading Risk System), after BTBS has demonstrated reliable simulation and validation. Historical backtesting is evidence for research, not proof of future profits.
